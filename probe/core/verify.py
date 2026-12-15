"""Quote verification: no insight reaches the founder unless its quote is in the cited turn."""

import re

from rapidfuzz import fuzz

from probe.core.ingest import Turn, is_interviewer
from probe.schemas import Insight

FUZZY_THRESHOLD = 90
WORD_MATCH = 85
MIN_QUOTE_WORDS = 3
LONG_QUOTE_WORDS = 10


def normalize(text: str) -> str:
    """Lowercase, unify quotes, drop punctuation and collapse whitespace."""
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def unmatched_words(quote: str, body: str) -> tuple[int, int]:
    """Return (missing_numbers, missing_words) for a quote against a turn. Both normalized.

    A word with a digit must appear exactly, because a changed number is the most dangerous
    fabrication. Other words match if exact or a near match (e.g. hour/hours).
    """
    turn_words = set(body.split())
    numbers = words = 0
    for word in quote.split():
        if word in turn_words:
            continue
        if any(c.isdigit() for c in word):
            numbers += 1
        elif not any(fuzz.ratio(word, w) >= WORD_MATCH for w in turn_words):
            words += 1
    return numbers, words


def verify(insight: Insight, turns: list[Turn]) -> bool:
    """Check the quote against ONLY the cited interviewee turn and set insight.verified.

    A quote passes if its normalized form is a substring of the turn. Otherwise it needs a
    rapidfuzz partial_ratio of at least 90 AND word-level support: every number must match
    exactly and at most one other word (only in quotes of 10 or more words) may be missing.
    This stops invented words hiding inside a long real quote. Quotes under 3 words are
    rejected as too short to be evidence.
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
        allowed = 1 if len(quote.split()) >= LONG_QUOTE_WORDS else 0
        numbers, words = unmatched_words(quote, body)
        ok = quote in body or (
            fuzz.partial_ratio(quote, body) >= FUZZY_THRESHOLD and numbers == 0 and words <= allowed
        )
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
