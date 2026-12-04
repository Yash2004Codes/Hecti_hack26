"""Quote verification: no insight reaches the founder unless its quote is in the cited turn."""

import re

from rapidfuzz import fuzz

from probe.core.ingest import Turn, is_interviewer
from probe.schemas import Insight

FUZZY_THRESHOLD = 90
MIN_QUOTE_WORDS = 3


def normalize(text: str) -> str:
    """Lowercase, unify quotes, drop punctuation and collapse whitespace."""
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def verify(insight: Insight, turns: list[Turn]) -> bool:
    """Check the quote against ONLY the cited interviewee turn and set insight.verified.

    A quote passes if its normalized form is a substring of the turn, or rapidfuzz
    partial_ratio is at least 90. Quotes under 3 words are rejected as too short to be evidence.
    """
    turn = next((t for t in turns if t.turn_id == insight.turn_id), None)
    quote = normalize(insight.quote)
    ok = False
    if (
        turn is not None
        and not is_interviewer(turn.speaker)
        and len(quote.split()) >= MIN_QUOTE_WORDS
    ):
        body = normalize(turn.text)
        ok = quote in body or fuzz.partial_ratio(quote, body) >= FUZZY_THRESHOLD
    insight.verified = ok
    return ok


def verify_all(
    insights: list[Insight], transcripts: dict[str, list[Turn]]
) -> tuple[list[Insight], int]:
    """Keep verified insights, drop the rest and return (kept, dropped_count).

    Items marked needs_manual_review carry no quote; they are kept untouched.
    """
    kept: list[Insight] = []
    dropped = 0
    for insight in insights:
        if insight.status == "needs_manual_review" or verify(
            insight, transcripts.get(insight.interview_id, [])
        ):
            kept.append(insight)
        else:
            dropped += 1
    return kept, dropped
