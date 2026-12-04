"""Insight extraction: the model proposes, Python verifies (see verify.py)."""

from pydantic import BaseModel

from probe.core.ingest import Chunk
from probe.llm.client import AllProvidersFailed, LLMClient
from probe.llm.prompts import EXTRACT_SYSTEM
from probe.schemas import Assumption, EvidenceType, Insight, Strength

STRONG_TYPES = {"past_behavior", "workaround"}


class RawInsight(BaseModel):
    """One insight as proposed by the model, before ids and verification."""

    turn_id: int
    quote: str
    claim: str
    evidence_type: EvidenceType
    strength: Strength


class ExtractionOutput(BaseModel):
    """Model reply for one chunk."""

    insights: list[RawInsight] = []


def format_chunk(chunk: Chunk, assumptions: list[str]) -> str:
    """Render the assumptions and numbered turns as the user prompt."""
    listed = "\n".join(f"{i}. {a}" for i, a in enumerate(assumptions, 1)) or "(none)"
    turns = "\n".join(f"[{t.turn_id}] {t.speaker}: {t.text}" for t in chunk.turns)
    return f"ASSUMPTIONS:\n{listed}\n\nINTERVIEW {chunk.interview_id}:\n{turns}"


def manual_review_insight(chunk: Chunk, n: int) -> Insight:
    """Placeholder for a chunk the models could not process. Never a fabricated finding."""
    return Insight(
        id=f"{chunk.interview_id}-review-{n}",
        interview_id=chunk.interview_id,
        turn_id=chunk.turns[0].turn_id,
        quote="",
        claim=(
            f"Turns {chunk.turns[0].turn_id}-{chunk.turns[-1].turn_id} could not be analyzed. "
            "Needs manual review."
        ),
        evidence_type="opinion",
        strength="weak",
        status="needs_manual_review",
    )


def extract(
    chunks: list[Chunk], assumptions: list[Assumption] | list[str], client: LLMClient
) -> list[Insight]:
    """Propose insights per chunk. Unverified; run verify_all afterwards.

    Strength is capped at weak unless the evidence is past behavior or a workaround.
    A chunk that fails after retries and fallbacks becomes a needs_manual_review item.
    """
    texts = [a if isinstance(a, str) else a.text for a in assumptions]
    counters: dict[str, int] = {}
    insights: list[Insight] = []
    for chunk in chunks:
        try:
            out = client.complete_json(
                "extract", EXTRACT_SYSTEM, format_chunk(chunk, texts), ExtractionOutput
            )
        except AllProvidersFailed:
            n = counters.get(chunk.interview_id, 0) + 1
            counters[chunk.interview_id] = n
            insights.append(manual_review_insight(chunk, n))
            continue
        for raw in out.insights:  # type: ignore[attr-defined]
            n = counters.get(chunk.interview_id, 0) + 1
            counters[chunk.interview_id] = n
            strength = raw.strength if raw.evidence_type in STRONG_TYPES else "weak"
            insights.append(
                Insight(
                    id=f"{chunk.interview_id}-{n}",
                    interview_id=chunk.interview_id,
                    turn_id=raw.turn_id,
                    quote=raw.quote,
                    claim=raw.claim,
                    evidence_type=raw.evidence_type,
                    strength=strength,
                )
            )
    return insights
