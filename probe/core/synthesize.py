"""Cross-interview synthesis from verified insights only (never raw transcripts)."""

from pydantic import BaseModel

from probe.llm.client import AllProvidersFailed, LLMClient
from probe.llm.prompts import GAP_SYSTEM, SYNTH_SYSTEM
from probe.schemas import Assumption, Insight

MIN_INTERVIEWS = 5
EVIDENCE_TYPES = {"past_behavior", "workaround"}


class Theme(BaseModel):
    """A group of related insights."""

    title: str
    summary: str
    insight_ids: list[str] = []


class Coverage(BaseModel):
    """Which insights support or contradict one assumption (1-based index)."""

    assumption_index: int
    supporting_ids: list[str] = []
    contradicting_ids: list[str] = []


class SynthesisOutput(BaseModel):
    """Model reply for the synthesis call."""

    themes: list[Theme] = []
    coverage: list[Coverage] = []


class FollowUp(BaseModel):
    """Follow-up questions for one assumption without evidence."""

    assumption_index: int
    questions: list[str] = []


class GapOutput(BaseModel):
    """Model reply for the gap-analysis call."""

    follow_ups: list[FollowUp] = []


class SynthesisResult(BaseModel):
    """Everything the reveal screen needs."""

    themes: list[Theme]
    assumptions: list[Assumption]
    interview_count: int
    banner: str | None
    warnings: list[str] = []


def sample_size_banner(interview_count: int) -> str | None:
    """Banner text for small samples. No percentages are ever computed anywhere."""
    if interview_count < MIN_INTERVIEWS:
        return (
            f"Only {interview_count} interview(s): too few to generalize. "
            "Read these as leads, not conclusions."
        )
    return None


def _format_insights(insights: list[Insight]) -> str:
    return "\n".join(
        f'{i.id} | {i.evidence_type} | {i.strength} | {i.claim} | "{i.quote[:200]}"'
        for i in insights
    )


def _numbered(assumptions: list[Assumption]) -> str:
    return "\n".join(f"{n}. {a.text}" for n, a in enumerate(assumptions, 1))


def synthesize(
    insights: list[Insight],
    assumptions: list[Assumption],
    interview_count: int,
    client: LLMClient,
) -> SynthesisResult:
    """Themes, assumption coverage and follow-up questions from verified insights.

    Only past_behavior and workaround insights count for or against an assumption; unknown
    ids returned by the model are discarded. Raises AllProvidersFailed if the synthesis call
    fails; a failed gap call only adds a warning.
    """
    verified = [i for i in insights if i.verified and i.status == "ok"]
    by_id = {i.id: i for i in verified}
    evidence = {i.id for i in verified if i.evidence_type in EVIDENCE_TYPES}
    result = [a.model_copy(deep=True) for a in assumptions]
    themes: list[Theme] = []
    warnings: list[str] = []

    if verified and assumptions:
        user = f"ASSUMPTIONS:\n{_numbered(assumptions)}\n\nINSIGHTS:\n{_format_insights(verified)}"
        out = client.complete_json("synthesize", SYNTH_SYSTEM, user, SynthesisOutput)
        for t in out.themes:  # type: ignore[attr-defined]
            ids = [i for i in t.insight_ids if i in by_id]
            if ids:
                themes.append(t.model_copy(update={"insight_ids": ids}))
        for c in out.coverage:  # type: ignore[attr-defined]
            if 1 <= c.assumption_index <= len(result):
                target = result[c.assumption_index - 1]
                target.supporting_ids = [i for i in c.supporting_ids if i in evidence]
                target.contradicting_ids = [i for i in c.contradicting_ids if i in evidence]

    gaps = [
        (n, a) for n, a in enumerate(result, 1) if not (a.supporting_ids or a.contradicting_ids)
    ]
    if gaps:
        user = "\n".join(f"{n}. {a.text}" for n, a in gaps)
        try:
            out = client.complete_json("gap_analysis", GAP_SYSTEM, user, GapOutput)
            for f in out.follow_ups:  # type: ignore[attr-defined]
                if any(n == f.assumption_index for n, _ in gaps):
                    result[f.assumption_index - 1].follow_up_questions = f.questions[:3]
        except AllProvidersFailed:
            warnings.append("Follow-up questions unavailable: needs manual review.")

    return SynthesisResult(
        themes=themes,
        assumptions=result,
        interview_count=interview_count,
        banner=sample_size_banner(interview_count),
        warnings=warnings,
    )
