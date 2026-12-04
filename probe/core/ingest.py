"""Transcript parsing, redaction and chunking. Pure functions, no model calls."""

import re
from pathlib import Path

from pydantic import BaseModel

SUPPORTED_SUFFIXES = {".txt", ".md", ".vtt"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w$])\+?\d[\d\s().-]{7,}\d(?!\w)")
SPEAKER_RE = re.compile(
    r"^\s*(?:\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*)?[\*_]*([A-Za-z][A-Za-z0-9 .'_-]{0,30}?)[\*_]*\s*:[\*_]*\s*(.*)$"
)
INTERVIEWER_RE = re.compile(
    r"^(interviewer|moderator|host|facilitator|researcher|i|q)\b", re.IGNORECASE
)


class EmptyTranscriptError(ValueError):
    """The transcript has no usable text."""


class Turn(BaseModel):
    """One speaker turn, numbered from 1."""

    turn_id: int
    speaker: str
    text: str


class Transcript(BaseModel):
    """A parsed, redacted interview."""

    interview_id: str
    turns: list[Turn]


class Chunk(BaseModel):
    """A run of whole turns sent to the model in one call."""

    interview_id: str
    turns: list[Turn]


def approx_tokens(text: str) -> int:
    """Rough token estimate: len(text) / 4."""
    return max(1, len(text) // 4)


def is_interviewer(speaker: str) -> bool:
    """True for labels like 'Interviewer', 'Moderator', 'I' or 'Q'."""
    return bool(INTERVIEWER_RE.match(speaker.strip()))


def _phone_sub(match: re.Match[str]) -> str:
    digits = sum(c.isdigit() for c in match.group())
    return "[PHONE]" if 9 <= digits <= 15 else match.group()


def redact_text(text: str) -> str:
    """Replace emails with [EMAIL] and phone-like numbers (9-15 digits) with [PHONE]."""
    return PHONE_RE.sub(_phone_sub, EMAIL_RE.sub("[EMAIL]", text))


def _vtt_to_lines(text: str) -> str:
    """Flatten WebVTT cues to 'Speaker: text' lines (voice tags become speaker labels)."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        for ln in lines[idx + 1 :]:
            voice = re.match(r"\s*<v(?:\.\w+)*\s+([^>]+)>(.*)", ln)
            ln = f"{voice.group(1).strip()}: {voice.group(2)}" if voice else ln
            out.append(re.sub(r"<[^>]+>", "", ln).strip())
    return "\n".join(out)


def _parse_lines(text: str) -> list[tuple[str, str]]:
    """Split text into (speaker, text) pairs using 'Name:' prefixes."""
    pairs: list[list[str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = SPEAKER_RE.match(line)
        if match:
            pairs.append([match.group(1).strip(), match.group(2).strip()])
        elif pairs:
            pairs[-1][1] += " " + line.strip()
        else:
            pairs.append(["Unknown", line.strip()])
    if pairs and all(p[0] == "Unknown" for p in pairs):  # no speaker labels at all
        paragraphs = [" ".join(b.split()) for b in re.split(r"\n\s*\n", text) if b.strip()]
        return [("Unknown", p) for p in paragraphs]
    return [(s, t.strip()) for s, t in pairs]


def _merge_adjacent(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    merged: list[tuple[str, str]] = []
    for speaker, text in pairs:
        if merged and merged[-1][0] == speaker:
            merged[-1] = (speaker, f"{merged[-1][1]} {text}".strip())
        else:
            merged.append((speaker, text))
    return merged


def parse_transcript(text: str, interview_id: str, suffix: str = ".txt") -> Transcript:
    """Parse txt/md/vtt text into numbered, redacted speaker turns."""
    text = redact_text(text.replace("\r\n", "\n"))
    is_vtt = suffix.lower() == ".vtt"
    pairs = _parse_lines(_vtt_to_lines(text) if is_vtt else text)
    if is_vtt:
        pairs = _merge_adjacent(pairs)
    turns = [
        Turn(turn_id=i, speaker=s, text=t) for i, (s, t) in enumerate((p for p in pairs if p[1]), 1)
    ]
    if not turns:
        raise EmptyTranscriptError(f"{interview_id}: no text found")
    return Transcript(interview_id=interview_id, turns=turns)


def load_transcript(path: str | Path) -> Transcript:
    """Read a .txt, .md or .vtt file; the file stem becomes the interview id."""
    p = Path(path)
    if p.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"unsupported file type: {p.suffix} (use txt, md or vtt)")
    return parse_transcript(p.read_text(encoding="utf-8", errors="replace"), p.stem, p.suffix)


def chunk_turns(turns: list[Turn], max_tokens: int = 2500) -> list[list[Turn]]:
    """Group whole turns into chunks of about max_tokens; a turn is never split."""
    chunks: list[list[Turn]] = []
    current: list[Turn] = []
    used = 0
    for turn in turns:
        cost = approx_tokens(f"{turn.speaker}: {turn.text}")
        if current and used + cost > max_tokens:
            chunks.append(current)
            current, used = [], 0
        current.append(turn)
        used += cost
    if current:
        chunks.append(current)
    return chunks


def chunk_transcript(transcript: Transcript, max_tokens: int = 2500) -> list[Chunk]:
    """Chunk one transcript, keeping its interview id on every chunk."""
    return [
        Chunk(interview_id=transcript.interview_id, turns=c)
        for c in chunk_turns(transcript.turns, max_tokens)
    ]
