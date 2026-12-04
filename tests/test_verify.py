from probe.core.ingest import Turn
from probe.core.verify import normalize, verify, verify_all
from probe.schemas import Insight

TURNS = [
    Turn(turn_id=1, speaker="Interviewer", text="What do you do today about invoices?"),
    Turn(
        turn_id=2,
        speaker="P1",
        text="Honestly, I use a spreadsheet, and it takes me about two hours every Friday.",
    ),
    Turn(turn_id=3, speaker="P1", text="I would definitely pay for something like that!"),
]


def ins(quote, turn_id=2, **kw):
    base = {
        "id": "p1-1",
        "interview_id": "p1",
        "turn_id": turn_id,
        "quote": quote,
        "claim": "c",
        "evidence_type": "past_behavior",
        "strength": "strong",
    }
    return Insight(**{**base, **kw})


def test_exact_quote_passes_and_sets_flag():
    i = ins("it takes me about two hours every Friday")
    assert verify(i, TURNS) and i.verified


def test_case_and_punctuation_are_normalized():
    assert verify(ins("HONESTLY I use a spreadsheet and it takes me about two hours"), TURNS)


def test_fuzzy_quote_with_small_slip_passes():
    assert verify(ins("I use a spreadsheet, and it takes me about two hour every Friday"), TURNS)


def test_hallucinated_quote_is_rejected():
    i = ins("We spend five thousand dollars a month on invoicing software")
    assert not verify(i, TURNS) and not i.verified


def test_real_quote_cited_to_wrong_turn_is_rejected():
    assert not verify(ins("it takes me about two hours every Friday", turn_id=3), TURNS)


def test_quote_from_interviewer_turn_is_rejected():
    assert not verify(ins("What do you do today about invoices", turn_id=1), TURNS)


def test_unknown_turn_and_short_quote_are_rejected():
    assert not verify(ins("a spreadsheet", turn_id=99), TURNS)
    assert not verify(ins("spreadsheet"), TURNS)


def test_verify_all_drops_and_counts():
    good = ins("it takes me about two hours every Friday", id="p1-1")
    bad = ins("totally invented statement about money", id="p1-2")
    review = ins("", id="p1-review-1", status="needs_manual_review")
    kept, dropped = verify_all([good, bad, review], {"p1": TURNS})
    assert [i.id for i in kept] == ["p1-1", "p1-review-1"] and dropped == 1


def test_normalize():
    assert normalize("  Don’t   STOP, now! ") == "don t stop now"
