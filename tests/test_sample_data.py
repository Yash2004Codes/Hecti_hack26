"""Checks that the synthetic sample data in data/sample/ is consistent with its gold file."""

import json
from pathlib import Path

import pytest

from probe.core.ingest import Transcript, is_interviewer, load_transcript, parse_transcript
from probe.core.verify import normalize, verify
from probe.schemas import Insight

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"
IDS = [f"p{i}" for i in range(1, 7)]
TRAP_KINDS = {
    "leading_question",
    "compliment",
    "hypothetical",
    "past_behavior_number",
    "workaround",
    "contradiction",
}
PROBLEM_TYPES = {"leading", "hypothetical", "closed", "compound"}


@pytest.fixture(scope="module")
def gold() -> dict:
    return json.loads((SAMPLE / "gold.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def transcripts() -> dict[str, Transcript]:
    return {i: load_transcript(SAMPLE / f"{i}.txt") for i in IDS}


def _key(item: dict) -> tuple[str, int]:
    return item["interview_id"], item["turn_id"]


def test_transcripts_have_enough_turns(transcripts: dict[str, Transcript]) -> None:
    for interview_id, transcript in transcripts.items():
        assert 20 <= len(transcript.turns) <= 45, interview_id
        assert transcript.interview_id == interview_id


def test_gold_quotes_are_verbatim_interviewee_turns(
    gold: dict, transcripts: dict[str, Transcript]
) -> None:
    for item in gold["insights"]:
        turns = transcripts[item["interview_id"]].turns
        turn = next(t for t in turns if t.turn_id == item["turn_id"])
        assert not is_interviewer(turn.speaker), item
        assert len(item["quote"].split()) >= 5, item
        assert normalize(item["quote"]) in normalize(turn.text), item
        insight = Insight(
            id="x",
            interview_id=item["interview_id"],
            turn_id=item["turn_id"],
            quote=item["quote"],
            claim="gold",
            evidence_type=item["evidence_type"],
            strength=item["strength"],
        )
        assert verify(insight, turns), item


def test_gold_insight_counts_and_rules(gold: dict) -> None:
    for interview_id in IDS:
        count = sum(1 for i in gold["insights"] if i["interview_id"] == interview_id)
        assert 4 <= count <= 8, interview_id
    for item in gold["insights"]:
        if item["direction"] is not None:
            assert item["evidence_type"] in {"past_behavior", "workaround"}, item
            assert item["assumption_index"] is not None, item
        if item["strength"] == "strong":
            assert item["evidence_type"] in {"past_behavior", "workaround"}, item


def test_gold_assumptions_match_file(gold: dict) -> None:
    data = json.loads((SAMPLE / "assumptions.json").read_text(encoding="utf-8"))
    assert [a["text"] for a in gold["assumptions"]] == data["assumptions"]
    assert [a["index"] for a in gold["assumptions"]] == list(range(1, len(data["assumptions"]) + 1))


def test_guide_bad_questions_appear_in_guide(gold: dict) -> None:
    lines = (SAMPLE / "guide.md").read_text(encoding="utf-8").splitlines()
    numbered = [ln.split(". ", 1)[1] for ln in lines if ln[:1].isdigit() and ". " in ln]
    assert len(numbered) == 12
    assert len(gold["guide_bad_questions"]) == 4
    for bad in gold["guide_bad_questions"]:
        assert bad["question"] in numbered


def test_assumption_lists_match_insights(gold: dict) -> None:
    for assumption in gold["assumptions"]:
        for direction, field in (("supports", "supporting"), ("contradicts", "contradicting")):
            expected = sorted(
                _key(i)
                for i in gold["insights"]
                if i["assumption_index"] == assumption["index"] and i["direction"] == direction
            )
            assert sorted(_key(i) for i in assumption[field]) == expected, assumption["index"]


def test_verdicts_match_lists(gold: dict) -> None:
    for a in gold["assumptions"]:
        has_s, has_c = bool(a["supporting"]), bool(a["contradicting"])
        expected = {
            (True, False): "supported",
            (False, True): "contradicted",
            (True, True): "mixed",
            (False, False): "no evidence",
        }[(has_s, has_c)]
        assert a["verdict"] == expected, a["index"]
    assert {a["verdict"] for a in gold["assumptions"]} == {
        "supported",
        "contradicted",
        "mixed",
        "no evidence",
    }


def test_all_trap_and_problem_kinds_present(gold: dict, transcripts: dict[str, Transcript]) -> None:
    counts = {k: sum(1 for t in gold["traps"] if t["kind"] == k) for k in TRAP_KINDS}
    assert all(n >= 2 for n in counts.values()), counts
    assert {b["problem_type"] for b in gold["guide_bad_questions"]} == PROBLEM_TYPES
    for trap in gold["traps"]:
        turns = transcripts[trap["interview_id"]].turns
        assert any(t.turn_id == trap["turn_id"] for t in turns), trap


def test_redaction_removes_planted_contact_details() -> None:
    raw = (SAMPLE / "p3.txt").read_text(encoding="utf-8")
    assert "maya.k@example.com" in raw
    assert "+33 6 12 34 56 78" in raw
    parsed = parse_transcript(raw, "p3")
    text = " ".join(t.text for t in parsed.turns)
    assert "maya.k@example.com" not in text
    assert "+33 6 12 34 56 78" not in text
    assert "[EMAIL]" in text
    assert "[PHONE]" in text


def test_gold_quotes_avoid_contact_turn(gold: dict, transcripts: dict[str, Transcript]) -> None:
    for item in gold["insights"]:
        turn = next(
            t for t in transcripts[item["interview_id"]].turns if t.turn_id == item["turn_id"]
        )
        assert "[EMAIL]" not in turn.text and "[PHONE]" not in turn.text, item
