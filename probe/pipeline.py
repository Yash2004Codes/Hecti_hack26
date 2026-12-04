"""End-to-end orchestration used by the CLI, the eval script and the Streamlit app."""

from dataclasses import dataclass

from probe.core.extract import extract
from probe.core.ingest import Transcript, chunk_transcript
from probe.core.synthesize import SynthesisResult, synthesize
from probe.core.verify import verify_all
from probe.llm.client import LLMClient
from probe.schemas import Assumption, Insight


@dataclass
class PipelineResult:
    """Output of one analysis run (before any founder decisions)."""

    insights: list[Insight]
    dropped_count: int
    synthesis: SynthesisResult
    stats: dict


def extract_verified(
    transcripts: list[Transcript], assumptions: list[Assumption], client: LLMClient
) -> tuple[list[Insight], int]:
    """Extract insights from every transcript and keep only quote-verified ones."""
    chunks = [c for t in transcripts for c in chunk_transcript(t)]
    proposed = extract(chunks, assumptions, client)
    return verify_all(proposed, {t.interview_id: t.turns for t in transcripts})


def run_pipeline(
    transcripts: list[Transcript], assumptions: list[Assumption], client: LLMClient
) -> PipelineResult:
    """Extract, verify and synthesize. The founder reviews the result afterwards.

    Stats accumulate on the client; call client.reset_stats() to start a fresh run.
    """
    insights, dropped = extract_verified(transcripts, assumptions, client)
    synthesis = synthesize(insights, assumptions, len(transcripts), client)
    return PipelineResult(insights, dropped, synthesis, client.stats.as_dict())
