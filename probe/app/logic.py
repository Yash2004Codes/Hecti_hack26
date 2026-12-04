"""Pure, UI-independent rules for the Streamlit app: review decisions, the export gate,
bulk dismiss, blind-first locking, agreement, coverage and report rendering.

Nothing here imports Streamlit, so every rule is unit-tested in tests/test_app_logic.py.
"""

import json
import re
from collections.abc import Iterable
from pathlib import Path

from probe.core.ingest import SUPPORTED_SUFFIXES, EmptyTranscriptError, redact_text
from probe.core.synthesize import SynthesisResult, sample_size_banner
from probe.llm.client import AllProvidersFailed, DemoCacheMiss
from probe.schemas import Assumption, GuideFlag, Insight

BULK_REASON = "bulk: compliment/hypothetical"
BULK_TYPES = frozenset({"compliment", "hypothetical"})
Mark = str  # "supported" | "contradicted" | "unclear"
MARKS: tuple[Mark, ...] = ("supported", "contradicted", "unclear")
LIST_PREFIX_RE = re.compile(r"^\d{1,3}[.)]\s+")
STEPS: tuple[str, ...] = ("Setup", "Guide audit", "Upload", "Blind-first", "Review", "Report")


MD_SPECIAL_RE = re.compile(r"([\\`*_{}\[\]()<>#+!|~$:])")


MD_UNESCAPE_RE = re.compile(r"\\(.)")


def unanalysed(insights: list[Insight]) -> list[str]:
    """Interview ids with at least one part the model could not process (sorted)."""
    return sorted({i.interview_id for i in insights if i.status == "needs_manual_review"})


def md_escape(text: str) -> str:
    """Escape Markdown so model or transcript text renders as plain text, never as links,
    images, HTML or Streamlit directives."""
    return MD_SPECIAL_RE.sub(r"\\\1", text.replace("\n", " "))


class DecisionError(ValueError):
    """A review decision that the rules do not allow."""


# ---------------------------------------------------------------- review decisions


def decide(
    insight: Insight, decision: str, reason: str | None = None, new_claim: str | None = None
) -> Insight:
    """Return a copy of `insight` with the founder's decision applied.

    Rules: accept needs nothing; reject and edit are overrides and need a one-line reason;
    edit changes only the claim (the verbatim quote is evidence and stays untouched);
    needs_manual_review items can only be rejected.
    """
    reason = (reason or "").strip()
    if decision not in ("accepted", "rejected", "edited", "pending"):
        raise DecisionError(f"unknown decision: {decision}")
    if insight.status == "needs_manual_review" and decision not in ("rejected", "pending"):
        raise DecisionError("Items that need manual review can only be rejected.")
    if decision in ("rejected", "edited") and not reason:
        raise DecisionError("Give a one-line reason for this override.")
    if "\n" in reason:
        raise DecisionError("Keep the reason to one line.")
    is_override = decision in ("rejected", "edited")
    update: dict = {"decision": decision, "override_reason": reason if is_override else None}
    if decision == "edited":
        claim = (new_claim or "").strip()
        if not claim:
            raise DecisionError("The edited claim cannot be empty.")
        update["claim"] = claim
    return insight.model_copy(update=update)


def bulk_candidates(insights: Iterable[Insight]) -> list[Insight]:
    """Pending compliment/hypothetical insights: the only ones bulk dismiss may touch."""
    return [i for i in insights if i.decision == "pending" and i.evidence_type in BULK_TYPES]


def bulk_dismiss(insights: list[Insight], confirmed: bool) -> list[Insight]:
    """Reject every bulk candidate with the bulk reason. Requires explicit confirmation.

    Never touches accepted/edited/rejected items or other evidence types, so it cannot
    bypass the export gate for anything else.
    """
    if not confirmed:
        raise DecisionError("Bulk dismiss needs confirmation.")
    ids = {i.id for i in bulk_candidates(insights)}
    return [
        (
            i.model_copy(update={"decision": "rejected", "override_reason": BULK_REASON})
            if i.id in ids
            else i
        )
        for i in insights
    ]


def progress(insights: list[Insight]) -> tuple[int, int]:
    """(resolved, total) for the review counter."""
    return sum(i.decision != "pending" for i in insights), len(insights)


def export_allowed(insights: list[Insight]) -> bool:
    """Export is blocked until every insight has a decision (an empty run has none pending)."""
    return all(i.decision != "pending" for i in insights)


def validated(insights: list[Insight]) -> list[Insight]:
    """Insights the founder accepted or edited: the only ones that are exported."""
    return [i for i in insights if i.decision in ("accepted", "edited") and i.verified]


def is_bulk_rejected(insight: Insight) -> bool:
    """True when the insight was rejected through bulk dismiss."""
    return insight.decision == "rejected" and insight.override_reason == BULK_REASON


# ---------------------------------------------------------------- guide audit


def decide_flag(flag: GuideFlag, decision: str, edited_rewrite: str | None = None) -> GuideFlag:
    """Apply accept/edit/reject to a guide flag; an edit replaces the rewrite."""
    if decision not in ("pending", "accepted", "edited", "rejected"):
        raise DecisionError(f"unknown decision: {decision}")
    update: dict = {"decision": decision}
    if decision == "edited":
        text = (edited_rewrite or "").strip()
        if not text:
            raise DecisionError("The edited question cannot be empty.")
        update["rewrite"] = text
    return flag.model_copy(update=update)


QUOTE_MAP = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def revised_guide(guide_text: str, flags: list[GuideFlag]) -> tuple[str, list[str]]:
    """The guide with accepted/edited rewrites put in place of the original questions.

    Curly and straight quotes match each other (the mapping is one character to one, so
    positions line up). Returns (revised text, questions that could not be found), so a
    rewrite is never dropped without the founder knowing.
    """
    out, missing = guide_text, []
    for f in flags:
        if f.decision not in ("accepted", "edited"):
            continue
        at = out.translate(QUOTE_MAP).find(f.question.translate(QUOTE_MAP))
        if at < 0:
            missing.append(f.question)
            continue
        out = out[:at] + f.rewrite + out[at + len(f.question) :]
    return out, missing


# ---------------------------------------------------------------- blind-first


def parse_assumptions(text: str) -> list[Assumption]:
    """One assumption per non-empty line; leading bullets and numbers are stripped."""
    out = []
    for line in text.splitlines():
        cleaned = LIST_PREFIX_RE.sub("", line.strip().lstrip("-*•").strip())
        if cleaned:  # assumptions go into cloud prompts too: redact like transcripts
            out.append(Assumption(text=redact_text(cleaned)))
    return out


def blind_lock_problems(
    takeaways: str, marks: dict[int, Mark | None], n_assumptions: int
) -> list[str]:
    """Why the founder cannot lock yet (empty list means Reveal may proceed)."""
    problems = []
    if len([t for t in takeaways.splitlines() if t.strip()]) < 1:
        problems.append("Write at least one takeaway in your own words.")
    missing = [n + 1 for n in range(n_assumptions) if marks.get(n) not in MARKS]
    if missing:
        problems.append(f"Mark every assumption (missing: {', '.join(map(str, missing))}).")
    return problems


def apply_marks(assumptions: list[Assumption], marks: dict[int, Mark | None]) -> list[Assumption]:
    """Copy the founder's locked marks onto the assumptions."""
    return [a.model_copy(update={"founder_mark": marks.get(n)}) for n, a in enumerate(assumptions)]


# ---------------------------------------------------------------- reveal and report


def agent_verdict(a: Assumption) -> str:
    """The agent's reading from evidence: supported, contradicted, mixed or no evidence."""
    if a.supporting_ids and a.contradicting_ids:
        return "mixed"
    if a.supporting_ids:
        return "supported"
    if a.contradicting_ids:
        return "contradicted"
    return "no evidence"


def with_validated_evidence(
    assumptions: list[Assumption], insights: list[Insight]
) -> list[Assumption]:
    """Assumptions whose supporting/contradicting ids keep only founder-validated insights."""
    ok = {i.id for i in validated(insights)}
    return [
        a.model_copy(
            update={
                "supporting_ids": [x for x in a.supporting_ids if x in ok],
                "contradicting_ids": [x for x in a.contradicting_ids if x in ok],
            }
        )
        for a in assumptions
    ]


def agreement_rows(assumptions: list[Assumption]) -> list[dict]:
    """One row per assumption comparing the founder's blind mark with the agent's verdict."""
    rows = []
    for a in assumptions:
        verdict = agent_verdict(a)
        agrees = a.founder_mark == verdict or (
            a.founder_mark == "unclear" and verdict in ("mixed", "no evidence")
        )
        rows.append(
            {
                "assumption": a.text,
                "you": a.founder_mark or "-",
                "agent": verdict,
                "match": "agree" if agrees else "differ",
            }
        )
    return rows


def agreement_summary(assumptions: list[Assumption]) -> str:
    """Counts only (never percentages): how often the founder and agent agreed."""
    rows = agreement_rows(assumptions)
    agree = sum(r["match"] == "agree" for r in rows)
    return f"You and Probe agreed on {agree} of {len(rows)} assumption(s)."


def coverage_matrix(
    assumptions: list[Assumption], insights: list[Insight], interview_ids: list[str]
) -> list[dict]:
    """Assumption x interview grid: '+' supports, '-' contradicts, '±' both, '' nothing.

    Uses only insights the founder validated, so rejected evidence never counts.
    """
    by_id = {i.id: i for i in validated(insights)}
    rows = []
    for a in assumptions:
        row: dict = {"assumption": a.text}
        for iid in interview_ids:
            sup = any(by_id[x].interview_id == iid for x in a.supporting_ids if x in by_id)
            con = any(by_id[x].interview_id == iid for x in a.contradicting_ids if x in by_id)
            row[iid] = "±" if sup and con else "+" if sup else "-" if con else ""
        rows.append(row)
    return rows


def friendly_error(exc: BaseException) -> str:
    """A plain-language message for the error states the UI must show."""
    if isinstance(exc, EmptyTranscriptError):
        return f"Empty transcript: {exc}. Upload a file with speaker turns."
    if isinstance(exc, DemoCacheMiss):
        return "Demo mode only replays the bundled sample. Load the sample data or add a key."
    if isinstance(exc, AllProvidersFailed):
        text = str(exc).lower()
        if "no providers" in text:
            return "No model is configured. Add a free key in .env or start Ollama."
        return (
            "Every model is unavailable right now (rate limit or offline). "
            "Wait a minute and retry, or switch to local mode. Nothing was guessed."
        )
    return f"Unexpected error ({type(exc).__name__}). Nothing was guessed; please retry."


def report_markdown(
    insights: list[Insight],
    synthesis: SynthesisResult,
    interview_ids: list[str],
    dropped: int,
    stats: dict,
    takeaways: str = "",
    blind: bool = True,
) -> str:
    """The exported report: validated insights only, plus honest counts.

    All model, transcript and founder text is Markdown-escaped, so a crafted transcript
    cannot add links, remote images or fake sections to the preview or the export.
    """
    keep = validated(insights)
    final = with_validated_evidence(synthesis.assumptions, insights)
    bulk = sum(is_bulk_rejected(i) for i in insights)
    manual = sum(
        i.decision == "rejected" and not is_bulk_rejected(i) and i.status == "ok" for i in insights
    )
    gaps_in_run = unanalysed(insights)
    full = [i for i in interview_ids if i not in gaps_in_run]
    lines = ["# Probe report", ""]
    banner = sample_size_banner(len(full))
    if banner:
        lines += [f"> **{banner}**", ""]
    if not blind:
        lines += ["> **Not blind: you saw an earlier reveal before these marks.**", ""]
    lines += [
        f"- Interviews uploaded: {len(interview_ids)}",
        f"- Interviews fully analysed: {len(full)}",
    ]
    if gaps_in_run:
        parts = sum(i.status != "ok" for i in insights)
        lines.append(
            f"- Not fully analysed (read these yourself): {', '.join(gaps_in_run)} "
            f"({parts} part(s) the model could not process)"
        )
    lines += [
        f"- Validated insights: {len(keep)}",
        f"- Rejected by you: {manual}",
        f"- Bulk-dismissed (compliment/hypothetical): {bulk}",
        f"- Unverifiable quotes dropped before review: {dropped}",
        _calls_line(stats),
        "",
        "## Validated insights",
        "",
    ]
    if not keep:
        lines.append("_None validated._")
    for i in keep:
        edited = " (edited by founder)" if i.decision == "edited" else ""
        lines += [
            f"- **{md_escape(i.claim)}**{edited}",
            f'  > "{md_escape(i.quote)}"',
            f"  `{i.interview_id}` turn {i.turn_id}, {i.evidence_type}, {i.strength}",
        ]
    lines += ["", "## Assumptions: you vs validated evidence", "", agreement_summary(final), ""]
    you = "You (blind)" if blind else "You (not blind)"
    lines += [f"| Assumption | {you} | Validated evidence | |", "|---|---|---|---|"]
    for r in agreement_rows(final):
        lines.append(f"| {_cell(r['assumption'])} | {r['you']} | {r['agent']} | {r['match']} |")
    lines += ["", "## Coverage (validated evidence)", ""]
    if interview_ids:
        lines.append("| Assumption | " + " | ".join(interview_ids) + " |")
        lines.append("|---" * (len(interview_ids) + 1) + "|")
        for row in coverage_matrix(final, insights, interview_ids):
            cells = " | ".join(
                "n/a" if i in gaps_in_run else (row[i] or " ") for i in interview_ids
            )
            lines.append(f"| {_cell(row['assumption'])} | {cells} |")
    gaps = [a for a in final if not (a.supporting_ids or a.contradicting_ids)]
    if gaps:
        lines += ["", "## What you did not hear: no validated evidence yet", ""]
        for a in gaps:
            lines.append(f"- **{md_escape(a.text)}**")
            lines += [f"  - Ask: {md_escape(q)}" for q in a.follow_up_questions]
    if takeaways.strip():
        when = "written before the reveal" if blind else "written after an earlier reveal"
        lines += ["", f"## Your own takeaways ({when})", ""]
        lines += [f"- {md_escape(t.strip())}" for t in takeaways.splitlines() if t.strip()]
    return "\n".join(lines) + "\n"


def _calls_line(stats: dict) -> str:
    calls, hits = stats.get("calls", 0), stats.get("cache_hits", 0)
    return f"- Model calls: {calls} (cache hits {hits}), approx. tokens: {stats.get('total_tokens', 0)}"


def _cell(text: str) -> str:
    return md_escape(text)  # escapes "|" too, so table cells cannot break the table


def report_pdf(markdown: str) -> bytes:
    """Render the Markdown report as a simple PDF (fpdf2, free and offline)."""
    from fpdf import FPDF  # local import: only needed on export

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    for raw in markdown.splitlines():
        line = _latin1(MD_UNESCAPE_RE.sub(r"\1", raw))  # PDF shows plain text
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 18)
            line = line[2:]
        elif line.startswith("## "):
            pdf.set_font("Helvetica", "B", 13)
            line = line[3:]
        elif line.startswith("|---"):
            continue
        else:
            pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 6, line.replace("**", "").replace("`", ""), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _latin1(text: str) -> str:
    """Core PDF fonts are Latin-1 only; map common symbols and replace the rest."""
    table = {"±": "+/-", "·": "-", "“": '"', "”": '"', "’": "'", "—": "-", "–": "-", "…": "..."}
    for k, v in table.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


# ---------------------------------------------------------------- navigation and sample data


def max_step(has_assumptions: bool, has_transcripts: bool, locked: bool, analysed: bool) -> int:
    """Highest stepper index the founder may open. Review/Report need a locked blind read."""
    if not has_assumptions:
        return 0
    if not has_transcripts:
        return 2
    if not (locked and analysed):
        return 3
    return 5


NOT_TRANSCRIPTS = frozenset({"guide.md", "readme.md"})


def load_sample_dir(path: str | Path) -> dict:
    """Read data/sample: transcripts (txt/md/vtt except guide/README), guide.md, assumptions.json.

    Missing pieces come back empty; the sample set is owned by the data team.
    """
    root = Path(path)
    out: dict = {"transcripts": [], "guide": "", "assumptions": []}
    if not root.is_dir():
        return out
    guide = root / "guide.md"
    if guide.is_file():
        out["guide"] = guide.read_text(encoding="utf-8")
    raw = root / "assumptions.json"
    if raw.is_file():
        data = json.loads(raw.read_text(encoding="utf-8"))
        items = data.get("assumptions", []) if isinstance(data, dict) else data
        out["assumptions"] = [
            x if isinstance(x, str) else str(x.get("text", "")) for x in items if x
        ]
    out["transcripts"] = sorted(
        p
        for p in root.iterdir()
        if p.suffix.lower() in SUPPORTED_SUFFIXES and p.name.lower() not in NOT_TRANSCRIPTS
    )
    return out


def in_view(insight: Insight, view: str) -> bool:
    """Review filter: All, Pending, Strong evidence or Weak evidence."""
    if view == "Pending":
        return insight.decision == "pending"
    if view == "Strong evidence":
        return insight.strength == "strong" and insight.status == "ok"
    if view == "Weak evidence":
        return insight.strength == "weak" or insight.status != "ok"
    return True


def review_order(insights: list[Insight]) -> list[int]:
    """Indices in review order: strong evidence, then weak, then manual-review items.

    Stable within each group, so the founder sees transcript order inside a group.
    """

    def rank(n: int) -> int:
        i = insights[n]
        if i.status != "ok":
            return 2
        return 0 if i.strength == "strong" else 1

    return sorted(range(len(insights)), key=rank)
