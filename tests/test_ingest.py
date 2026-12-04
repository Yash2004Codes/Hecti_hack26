import pytest

from probe.core.ingest import (
    EmptyTranscriptError,
    Turn,
    chunk_turns,
    is_interviewer,
    load_transcript,
    parse_transcript,
    redact_text,
)

TXT = """Interviewer: How do you track invoices today?
P1: I use a spreadsheet, honestly. It takes me about two hours every Friday.
It is a mess.
Interviewer: What happened last time?
**P1:** I missed a payment of $1,200 in March.
"""


def test_speaker_parsing_and_continuation_lines():
    t = parse_transcript(TXT, "p1")
    assert [x.speaker for x in t.turns] == ["Interviewer", "P1", "Interviewer", "P1"]
    assert [x.turn_id for x in t.turns] == [1, 2, 3, 4]
    assert t.turns[1].text.endswith("It is a mess.")


def test_markdown_bold_speaker_and_numbers_survive():
    t = parse_transcript(TXT, "p1", ".md")
    assert "$1,200" in t.turns[3].text


def test_redaction():
    out = redact_text("Mail me at jane.doe@example.com or call +33 6 12 34 56 78 or 555-123-4567.")
    assert "[EMAIL]" in out and out.count("[PHONE]") == 2 and "@" not in out


def test_redaction_keeps_ordinary_numbers():
    text = "I pay $40 a month, 3 hours a week, since 2024-12-04, about 2500 euros."
    assert redact_text(text) == text


def test_redaction_happens_at_ingest():
    t = parse_transcript("P1: reach me at a@b.io or 06 12 34 56 78", "p1")
    assert "[EMAIL]" in t.turns[0].text and "[PHONE]" in t.turns[0].text


def test_no_speaker_labels_splits_paragraphs():
    t = parse_transcript("First paragraph here.\n\nSecond paragraph here.", "x")
    assert len(t.turns) == 2 and t.turns[0].speaker == "Unknown"


def test_vtt_voice_tags_and_merge():
    vtt = (
        "WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\n<v Interviewer>What do you do now?</v>\n\n"
        "2\n00:00:03.500 --> 00:00:05.000\n<v P1>I use a spreadsheet</v>\n\n"
        "3\n00:00:05.100 --> 00:00:07.000\n<v P1>every single week.</v>\n"
    )
    t = parse_transcript(vtt, "v1", ".vtt")
    assert [x.speaker for x in t.turns] == ["Interviewer", "P1"]
    assert t.turns[1].text == "I use a spreadsheet every single week."


def test_empty_transcript_raises():
    with pytest.raises(EmptyTranscriptError):
        parse_transcript("   \n\n", "x")


def test_load_rejects_unknown_type(tmp_path):
    f = tmp_path / "a.pdf"
    f.write_text("x")
    with pytest.raises(ValueError):
        load_transcript(f)


def test_load_uses_file_stem(tmp_path):
    f = tmp_path / "interview_7.txt"
    f.write_text("P1: hello there friend")
    assert load_transcript(f).interview_id == "interview_7"


def test_chunking_never_splits_a_turn():
    turns = [Turn(turn_id=i, speaker="P1", text="word " * 100) for i in range(1, 11)]
    chunks = chunk_turns(turns, max_tokens=300)
    assert sum(len(c) for c in chunks) == 10 and len(chunks) > 1
    assert [t.turn_id for c in chunks for t in c] == list(range(1, 11))


def test_oversized_turn_gets_its_own_chunk():
    turns = [
        Turn(turn_id=1, speaker="P1", text="x" * 40000),
        Turn(turn_id=2, speaker="P1", text="hi"),
    ]
    assert [len(c) for c in chunk_turns(turns, max_tokens=100)] == [1, 1]


def test_is_interviewer():
    assert is_interviewer("Interviewer") and is_interviewer("Q") and not is_interviewer("P1")
    assert not is_interviewer("Ivan")
