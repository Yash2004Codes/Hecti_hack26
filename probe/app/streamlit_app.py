"""Probe Streamlit app: six steps with the founder in charge at every decision.

Run: streamlit run probe/app/streamlit_app.py   (DEMO_MODE=true needs no key)
All rules live in probe/app/logic.py; this file only draws screens and stores state.
"""

import hashlib
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # `streamlit run` only puts probe/app/ on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st

from probe.app import logic, theme
from probe.config import load_config
from probe.core.cache import Cache
from probe.core.guide_audit import audit
from probe.core.ingest import (
    EmptyTranscriptError,
    load_transcript,
    parse_transcript,
)
from probe.core.synthesize import sample_size_banner
from probe.llm.client import LLMClient
from probe.pipeline import run_pipeline

SAMPLE_DIR = ROOT / "data" / "sample"
MODES = {"demo": "Demo (no key, replays sample)", "cloud": "Free cloud keys", "local": "Local only"}
EVIDENCE_BADGE = {
    "past_behavior": ":green-badge[past behavior]",
    "workaround": ":green-badge[workaround]",
    "opinion": ":orange-badge[opinion]",
    "hypothetical": ":red-badge[hypothetical]",
    "compliment": ":red-badge[compliment]",
}

DEFAULTS: dict = {
    "step": 0,
    "mode": None,
    "assumptions_text": "",
    "assumptions": [],
    "guide_text": "",
    "flags": None,
    "transcripts": [],
    "takeaways": "",
    "marks": {},
    "locked": False,
    "result": None,
    "insights": [],
    "originals": {},
    "audit_no": 0,  # bumped per audit so edit boxes get new keys (browser drops stale text)
    "ver": {},  # per-insight version, bumped per decision for the same reason
    "error": None,
}


def init_state() -> None:
    """Fill missing session keys with defaults."""
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value.copy() if hasattr(value, "copy") else value
    if st.session_state.mode is None:
        st.session_state.mode = "demo" if load_config().demo_mode else "cloud"


def bound(widget, label: str, field: str, **kwargs):
    """Draw a widget whose value persists in session field `field` across steps and reruns.

    Streamlit drops widget keys when a widget is not drawn, so the widget uses its own key
    (re-seeded from the field) and every change is copied back to the field.
    """
    s = st.session_state
    wkey = f"w_{field}"
    if wkey not in s:
        s[wkey] = s[field]
    s[field] = widget(label, key=wkey, **kwargs)
    return s[field]


def set_field(field: str, value) -> None:
    """Change a persisted field from code and re-seed its widget."""
    st.session_state[field] = value
    st.session_state.pop(f"w_{field}", None)


def get_client() -> LLMClient:
    """One client per session and mode. Tests may place one in st.session_state["_client"]."""
    s = st.session_state
    if s.get("_client") is not None and s.get("_client_mode") in (s.mode, "test"):
        return s["_client"]
    mode = s.mode
    config = replace(load_config(), demo_mode=mode == "demo", local_only=mode == "local")
    if mode == "demo":
        cache = Cache(":memory:")
        demo = Path(config.demo_cache_path)
        demo = demo if demo.is_absolute() else ROOT / demo
        if demo.is_file():
            cache.import_json(str(demo))
    else:
        cache = Cache(config.cache_path)
    s["_client"], s["_client_mode"] = LLMClient(config, cache=cache), mode
    return s["_client"]


def show_error() -> None:
    """Render and clear the last error."""
    if st.session_state.error:
        st.error(st.session_state.error)
        st.session_state.error = None


def locked_note() -> None:
    """Explain why inputs are frozen and offer an explicit, confirmed fresh start."""
    st.info("Your blind reading is locked, so assumptions and transcripts are frozen.")
    with st.expander("Start a new analysis"):
        ok = st.checkbox("Discard my marks, takeaways and every review decision", key="reset_ok")
        if st.button("Start over", disabled=not ok):
            mode, guide = st.session_state.mode, st.session_state.guide_text
            seen = bool(st.session_state.get("result")) or st.session_state.get("revealed_once")
            for key in list(st.session_state.keys()):
                if not str(key).startswith("_client"):
                    del st.session_state[key]
            init_state()
            st.session_state.mode, st.session_state.guide_text = mode, guide
            st.session_state.revealed_once = bool(seen)  # a new run after a reveal is not blind
            st.rerun()


# ---------------------------------------------------------------- stepper


def stepper() -> None:
    """Top stepper; later steps unlock only when their prerequisites are met."""
    s = st.session_state
    limit = logic.max_step(bool(s.assumptions), bool(s.transcripts), s.locked, s.result is not None)
    s.step = min(s.step, limit)
    cols = st.columns(len(logic.STEPS))
    for n, (col, name) in enumerate(zip(cols, logic.STEPS, strict=True)):
        kind = "primary" if n == s.step else "secondary"
        if col.button(
            f"{n + 1}. {name}", key=f"nav{n}", type=kind, disabled=n > limit, width="stretch"
        ):
            s.step = n
            st.rerun()


def go(step: int) -> None:
    """Move to a step on the next rerun."""
    st.session_state.step = step
    st.rerun()


# ---------------------------------------------------------------- 1. setup


def screen_setup() -> None:
    s = st.session_state
    with st.container(key="hero"):
        st.markdown("## Hear what customers did, not what they say they would do.")
        st.markdown(
            "Probe audits your interview guide, pulls evidence from your transcripts and "
            "checks every quote against the source. You commit to your own reading first. "
            "Probe proposes; you decide what is true."
        )
    st.subheader("Set up the run")
    before = s.mode
    mode = bound(
        st.radio,
        "Where should the model run?",
        "mode",
        options=list(MODES),
        format_func=MODES.get,
        horizontal=True,
    )
    if mode != before:
        s["_client"] = None
    st.caption(
        {
            "local": "Local only: Ollama on this laptop. Nothing leaves your machine.",
            "cloud": "Emails and phone numbers are redacted before any cloud call.",
            "demo": "Demo replays saved answers for the bundled sample data and its "
            "assumptions only.",
        }[mode]
    )
    if s.locked:
        locked_note()
    bound(
        st.text_area,
        "Your assumptions, one per line",
        "assumptions_text",
        placeholder="Freelancers lose hours every week on invoices",
        height=140,
        disabled=s.locked,
    )
    sample = logic.load_sample_dir(SAMPLE_DIR)
    c1, c2 = st.columns(2)
    if c2.button("Use sample assumptions", disabled=s.locked or not sample["assumptions"]):
        set_field("assumptions_text", "\n".join(sample["assumptions"]))
        st.rerun()
    if c1.button("Continue", type="primary"):
        if not s.locked:
            parsed = logic.parse_assumptions(s.assumptions_text)
            if not parsed:
                st.warning("Add at least one assumption to test.")
                return
            if [a.text for a in parsed] != [a.text for a in s.assumptions]:
                s.assumptions, s.marks = parsed, {}
        go(1)


# ---------------------------------------------------------------- 2. guide audit


def screen_guide() -> None:
    s = st.session_state
    st.subheader("Guide audit")
    st.write(
        "Paste your interview guide. Probe flags leading, hypothetical, closed and "
        "compound questions and suggests a past-behavior rewrite. Optional."
    )
    sample_guide = logic.load_sample_dir(SAMPLE_DIR)["guide"]
    if sample_guide and st.button("Use sample guide", disabled=s.guide_text == sample_guide):
        set_field("guide_text", sample_guide)  # exact file text, so demo replay hits the cache
        st.rerun()
    bound(st.text_area, "Interview guide", "guide_text", height=180)
    c1, c2 = st.columns(2)
    if c1.button("Audit my guide", disabled=not s.guide_text.strip()):
        try:
            with st.spinner("Auditing questions..."):
                s.flags = audit(s.guide_text, get_client())
            s.audit_no += 1
        except Exception as exc:  # noqa: BLE001 - every failure gets a friendly message
            s.error = logic.friendly_error(exc)
        st.rerun()
    if c2.button("Skip to upload" if s.flags is None else "Continue to upload", type="primary"):
        go(2)
    show_error()
    if s.flags is None:
        return
    if not s.flags:
        st.success("No problem questions found.")
        return
    done = sum(f.decision != "pending" for f in s.flags)
    st.caption(f"{done} of {len(s.flags)} flags decided")
    for n, flag in enumerate(s.flags):
        with st.container(border=True):
            left, right = st.columns(2)
            left.markdown(
                f"**Original** :red-badge[{flag.problem_type}]\n\n{logic.md_escape(flag.question)}"
            )
            right.markdown(
                f"**Suggested rewrite** _({flag.decision})_\n\n{logic.md_escape(flag.rewrite)}"
            )
            edit = st.text_input(
                "Your version", value=flag.rewrite, key=f"flag_edit{s.audit_no}_{n}"
            )
            b1, b2, b3 = st.columns(3)
            if b1.button("Accept", key=f"flag_acc{n}"):
                s.flags[n] = logic.decide_flag(flag, "accepted")
                st.rerun()
            if b2.button("Save edit", key=f"flag_edit_btn{n}", disabled=edit == flag.rewrite):
                s.flags[n] = logic.decide_flag(flag, "edited", edit)
                st.rerun()
            if b3.button("Reject", key=f"flag_rej{n}"):
                s.flags[n] = logic.decide_flag(flag, "rejected")
                st.rerun()
    revised, missing = logic.revised_guide(s.guide_text, s.flags)
    for q in missing:
        st.warning(f"Could not find this question in your guide; edit it by hand: {q}")
    st.download_button("Download revised guide", revised, file_name="guide_revised.md")


# ---------------------------------------------------------------- 3. upload


def screen_upload() -> None:
    s = st.session_state
    st.subheader("Upload transcripts")
    if s.locked:
        locked_note()
    else:
        files = st.file_uploader(
            "Transcripts (.txt, .md, .vtt). Use synthetic or consented interviews only.",
            type=["txt", "md", "vtt"],
            accept_multiple_files=True,
        )
        c1, c2 = st.columns(2)
        if c1.button("Add uploaded files", disabled=not files):
            added, errors = [], []
            for f in files or []:
                try:
                    text = f.getvalue().decode("utf-8", errors="replace")
                    added.append(parse_transcript(text, Path(f.name).stem, Path(f.name).suffix))
                except EmptyTranscriptError as exc:
                    errors.append(logic.friendly_error(exc))
            _add_transcripts(added)
            s.error = " ".join(errors) or None
            st.rerun()
        sample = logic.load_sample_dir(SAMPLE_DIR)
        if c2.button("Load sample data", disabled=not sample["transcripts"]):
            _add_transcripts([load_transcript(p) for p in sample["transcripts"]])
            if sample["guide"] and not s.guide_text.strip():
                set_field("guide_text", sample["guide"])
            st.rerun()
        if not sample["transcripts"]:
            c2.caption("Sample data is not in data/sample yet.")
    show_error()

    if s.transcripts:
        n = len(s.transcripts)
        st.write(f"**{n} interview(s)** loaded:")
        st.dataframe(
            [{"interview": t.interview_id, "turns": len(t.turns)} for t in s.transcripts],
            hide_index=True,
        )
        if n < 5:
            st.warning(f"Only {n} interview(s): too few to generalize.")
        b1, b2 = st.columns(2)
        if b1.button("Clear transcripts", disabled=s.locked):
            s.transcripts = []
            st.rerun()
        if b2.button("Continue to blind-first", type="primary"):
            go(3)


def _add_transcripts(new: list) -> None:
    """Add or replace transcripts by interview id (only possible before the blind lock)."""
    s = st.session_state
    by_id = {t.interview_id: t for t in s.transcripts}
    by_id.update({t.interview_id: t for t in new})
    s.transcripts = list(by_id.values())


# ---------------------------------------------------------------- 4. blind-first


def screen_blind() -> None:
    s = st.session_state
    st.subheader("Blind-first: your reading before Probe's")
    if s.locked:
        st.success("Your reading is locked and cannot be changed.")
        st.text_area("Your takeaways (locked)", value=s.takeaways, disabled=True)
        for n, a in enumerate(s.assumptions):
            st.write(f"{n + 1}. {a.text}: **{a.founder_mark}**")
        if s.result is None:
            show_error()
            if st.button("Retry analysis", type="primary"):
                _analyse()
        elif st.button("Go to review", type="primary"):
            go(4)
        return

    st.write("Commit to what **you** heard. Probe's analysis is not run until you lock.")
    bound(st.text_area, "Your top takeaways, one per line", "takeaways", height=120)
    for n, a in enumerate(s.assumptions):
        current = s.marks.get(n)
        s.marks[n] = st.radio(
            f"{n + 1}. {a.text}",
            logic.MARKS,
            index=logic.MARKS.index(current) if current in logic.MARKS else None,
            horizontal=True,
            key=f"mark{n}",
        )
    problems = logic.blind_lock_problems(s.takeaways, s.marks, len(s.assumptions))
    for p in problems:
        st.caption(f"• {p}")
    if st.button("Lock and reveal", type="primary", disabled=bool(problems)):
        s.assumptions = logic.apply_marks(s.assumptions, s.marks)
        s.locked = True
        _analyse()


def _analyse() -> None:
    """Run the pipeline once the founder has locked. Failures never produce guesses."""
    s = st.session_state
    client = get_client()
    client.reset_stats()
    try:
        with st.spinner("Extracting and verifying quotes..."):
            s.result = run_pipeline(s.transcripts, s.assumptions, client)
        s.insights = list(s.result.insights)
        s.originals = {i.id: i for i in s.result.insights}
        s.step = 4
    except Exception as exc:  # noqa: BLE001
        s.error = logic.friendly_error(exc)
    st.rerun()


# ---------------------------------------------------------------- 5. review


def screen_review() -> None:
    s = st.session_state
    res = s.result
    st.subheader("Review: you vs Probe")
    ids = [t.interview_id for t in s.transcripts]
    gaps = logic.unanalysed(s.insights)
    banner = sample_size_banner(len([i for i in ids if i not in gaps]))
    if banner:
        st.warning(banner)
    if gaps:
        st.warning(
            f"Not fully analysed: {', '.join(gaps)}. The model failed on part of these "
            "interviews. Read them yourself; Probe did not guess."
        )
    if s.get("revealed_once"):
        st.info("Not blind: you saw an earlier reveal. The report says so.")
    for w in res.synthesis.warnings:
        st.info(w)
    st.write(logic.agreement_summary(res.synthesis.assumptions))
    st.dataframe(logic.agreement_rows(res.synthesis.assumptions), hide_index=True)
    if res.dropped_count:
        st.info(
            f"{res.dropped_count} unverifiable insight(s) dropped: their quote was not "
            "found in the cited turn."
        )

    done, total = logic.progress(s.insights)
    st.progress(done / total if total else 1.0, text=f"{done} of {total} insights resolved")
    if not total:
        st.info("No verified insights in this run. You can still export the report.")
    _bulk_dismiss()
    show_error()
    view = st.segmented_control(
        "Show", ["All", "Pending", "Strong evidence", "Weak evidence"], default="All", key="view"
    )
    shown = 0
    for n in logic.review_order(s.insights):  # strong evidence first, manual review last
        ins = s.insights[n]
        if logic.in_view(ins, view or "All"):
            _insight_card(n, ins)
            shown += 1
    if total and not shown:
        st.caption("Nothing in this view. Choose another filter.")
    if logic.export_allowed(s.insights):
        if st.button("Continue to report", type="primary"):
            go(5)
    else:
        st.caption("Export unlocks when every insight has a decision.")


def _bulk_dismiss() -> None:
    s = st.session_state
    candidates = logic.bulk_candidates(s.insights)
    if not candidates:
        return
    ids = ",".join(i.id for i in candidates)  # the confirm is tied to this exact set
    key = "bulk_ok_" + hashlib.sha256(ids.encode()).hexdigest()[:12]
    with st.expander(f"Bulk dismiss weak evidence ({len(candidates)} compliment/hypothetical)"):
        st.write(
            "Rejects only pending **compliment** and **hypothetical** insights, recorded "
            f"with reason “{logic.BULK_REASON}”."
        )
        ok = st.checkbox(f"Yes, reject these {len(candidates)} insight(s)", key=key)
        if st.button("Bulk dismiss", disabled=not ok):
            s.insights = logic.bulk_dismiss(s.insights, confirmed=ok)
            st.rerun()


def _insight_card(n: int, ins) -> None:
    s = st.session_state
    original = s.originals.get(ins.id, ins)
    manual = ins.status == "needs_manual_review"
    v = s.ver.get(ins.id, 0)
    card_key = f"card-done-{n}" if ins.decision != "pending" else f"card-{n}"
    with st.container(border=True, key=card_key):
        head = f"**{logic.md_escape(ins.claim)}**"
        if manual:
            st.markdown(f"{head}  \n:violet-badge[needs manual review]")
            st.caption(
                "Probe could not analyse this part. It can only be rejected; read the "
                "turns yourself."
            )
        else:
            tick = ":green-badge[:material/verified: quote verified]" if ins.verified else ""
            strength = ":blue-badge[strong]" if ins.strength == "strong" else ":gray-badge[weak]"
            st.markdown(f"{head}\n\n> {logic.md_escape(ins.quote)}")
            st.markdown(
                f"Interview `{ins.interview_id}`, turn {ins.turn_id} &nbsp; "
                f"{EVIDENCE_BADGE[ins.evidence_type]} {strength} {tick}"
            )
        if ins.decision != "pending":
            why = f": {logic.md_escape(ins.override_reason)}" if ins.override_reason else ""
            st.caption(f"Decision: **{ins.decision}**{why}")
        left, right = st.columns(2) if not manual else (st.container(), None)
        reason = left.text_input(
            "One-line reason (needed to reject or edit)", key=f"reason{n}_{v}", max_chars=200
        )
        new_claim = (
            ins.claim
            if right is None
            else right.text_input("Edit claim", value=ins.claim, key=f"claim{n}_{v}")
        )
        b1, b2, b3, b4 = st.columns(4)
        action = None
        if b1.button("Accept", key=f"acc{n}", disabled=manual):
            action = ("accepted", None)
        if b2.button("Reject", key=f"rej{n}"):
            action = ("rejected", None)
        if b3.button("Save edit", key=f"edit{n}", disabled=manual or new_claim == original.claim):
            action = ("edited", new_claim)
        if b4.button("Undo", key=f"undo{n}", disabled=ins.decision == "pending"):
            action = ("pending", None)
        if action:
            try:  # always decide from Probe's original, so an accept never keeps an edit
                s.insights[n] = logic.decide(original, action[0], reason, action[1])
                s.ver[ins.id] = v + 1  # fresh boxes: cleared reason, claim from the decision
            except logic.DecisionError as exc:
                s.error = f"{ins.id}: {exc}"
            st.rerun()


# ---------------------------------------------------------------- 6. report


def screen_report() -> None:
    s = st.session_state
    st.subheader("Report")
    if not logic.export_allowed(s.insights):
        st.warning("Resolve every insight on the Review step before exporting.")
        return
    ids = [t.interview_id for t in s.transcripts]
    stats = s.result.stats  # snapshot of this analysis run
    md = logic.report_markdown(
        s.insights,
        s.result.synthesis,
        ids,
        s.result.dropped_count,
        stats,
        s.takeaways,
        blind=not s.get("revealed_once", False),
    )
    m1, m2, m3 = st.columns(3)
    m1.metric("Validated insights", len(logic.validated(s.insights)))
    m2.metric("Model calls (this run)", stats["calls"])
    m3.metric("Approx. tokens (this run)", stats["total_tokens"])
    final = logic.with_validated_evidence(s.result.synthesis.assumptions, s.insights)
    st.dataframe(logic.coverage_matrix(final, s.insights, ids), hide_index=True)
    st.caption("Coverage: + supports, - contradicts, ± both (validated evidence only).")
    d1, d2 = st.columns(2)
    d1.download_button("Download Markdown", md, file_name="probe_report.md", type="primary")
    d2.download_button(
        "Download PDF", logic.report_pdf(md), file_name="probe_report.pdf", mime="application/pdf"
    )
    with st.expander("Preview", expanded=True), st.container(key="preview"):
        st.markdown(md)


def sidebar() -> None:
    """Live run panel: where data goes, what the run cost, how far the review is."""
    s = st.session_state
    with st.sidebar, st.container(key="sidebar-run"):
        st.markdown("### This run")
        st.markdown(
            {
                "local": ":green-badge[:material/lock: Local only] Nothing leaves this laptop.",
                "cloud": ":orange-badge[:material/cloud: Free cloud] Emails and phone numbers "
                "are redacted before each call.",
                "demo": ":blue-badge[:material/play_circle: Demo] Saved answers, no calls.",
            }[s.mode]
        )
        c1, c2 = st.columns(2)
        c1.metric("Interviews", len(s.transcripts))
        done, total = logic.progress(s.insights)
        c2.metric("Decided", f"{done}/{total}" if s.result else "-")
        client = s.get("_client")
        if client is not None:
            stats = client.stats.as_dict()
            c1.metric("Model calls", stats["calls"])
            c2.metric("Cache hits", stats["cache_hits"])
            if stats["calls"]:
                st.caption(f"About {stats['total_tokens']:,} tokens this run.")
        if s.result and s.result.dropped_count:
            st.caption(f"{s.result.dropped_count} unverifiable quote(s) dropped.")
        st.caption("Probe proposes. You decide.")


SCREENS = (screen_setup, screen_guide, screen_upload, screen_blind, screen_review, screen_report)


def main() -> None:
    """Entry point for `streamlit run`."""
    st.set_page_config(page_title="Probe", page_icon="🔎", layout="wide")
    init_state()
    st.markdown(theme.CSS, unsafe_allow_html=True)  # constant stylesheet, no user content
    sidebar()
    st.title("🔎 Probe")
    stepper()
    st.divider()
    SCREENS[st.session_state.step]()


main()
