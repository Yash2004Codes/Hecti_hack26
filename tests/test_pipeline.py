"""Guide audit, extraction, synthesis and the full pipeline against a scripted fake model."""

import json

from probe.config import Config
from probe.core.cache import Cache
from probe.core.extract import extract
from probe.core.guide_audit import audit
from probe.core.ingest import chunk_transcript, parse_transcript
from probe.core.synthesize import sample_size_banner, synthesize
from probe.llm.client import LLMClient, Provider, TransientError
from probe.pipeline import run_pipeline
from probe.schemas import Assumption, Insight

TRANSCRIPT = (
    "Interviewer: How do you handle invoices today?\n"
    "P1: I use a spreadsheet and it takes me about two hours every Friday.\n"
    "Interviewer: Would you pay for a tool?\n"
    "P1: Sure, that sounds like a great idea, I would love it.\n"
)
PROVIDER = Provider("fake", "http://x", "m", "k")


def fake_model(system, user):
    if "audit" in system:
        return {
            "flags": [
                {
                    "question": "Would you pay?",
                    "problem_type": "hypothetical",
                    "rewrite": "Tell me about the last time you paid for a tool.",
                }
            ]
        }
    if "extract evidence" in system:
        return {
            "insights": [
                {
                    "turn_id": 2,
                    "quote": "it takes me about two hours every Friday",
                    "claim": "Spends 2h weekly on invoices",
                    "evidence_type": "past_behavior",
                    "strength": "strong",
                },
                {
                    "turn_id": 4,
                    "quote": "that sounds like a great idea, I would love it",
                    "claim": "Likes the idea",
                    "evidence_type": "compliment",
                    "strength": "strong",
                },
                {
                    "turn_id": 2,
                    "quote": "we pay nine thousand euros for invoicing software",
                    "claim": "invented",
                    "evidence_type": "past_behavior",
                    "strength": "strong",
                },
            ]
        }
    if "synthesize" in system:
        return {
            "themes": [
                {
                    "title": "Manual work",
                    "summary": "Invoices by hand",
                    "insight_ids": ["p1-1", "ghost-9"],
                }
            ],
            "coverage": [{"assumption_index": 1, "supporting_ids": ["p1-1", "p1-2", "ghost-9"]}],
        }
    return {
        "follow_ups": [{"assumption_index": 2, "questions": ["When did you last switch tools?"]}]
    }


def client(model=fake_model):
    def chat(provider, system, user, timeout):
        return json.dumps(model(system, user))

    return LLMClient(
        Config(), cache=Cache(), providers=[PROVIDER], chat_fn=chat, sleep=lambda s: None
    )


def test_guide_audit_returns_pending_flags():
    flags = audit("1. Would you pay?", client())
    assert (
        len(flags) == 1
        and flags[0].decision == "pending"
        and flags[0].problem_type == "hypothetical"
    )


def test_extract_caps_strength_for_non_behavior():
    t = parse_transcript(TRANSCRIPT, "p1")
    out = extract(chunk_transcript(t), ["Founders lose time on invoices"], client())
    assert [i.id for i in out] == ["p1-1", "p1-2", "p1-3"]
    assert out[1].evidence_type == "compliment" and out[1].strength == "weak"


def test_failed_chunk_becomes_manual_review_never_a_guess():
    def always_429(provider, system, user, timeout):
        raise TransientError("429")

    c = LLMClient(
        Config(), cache=Cache(), providers=[PROVIDER], chat_fn=always_429, sleep=lambda s: None
    )
    out = extract(chunk_transcript(parse_transcript(TRANSCRIPT, "p1")), ["a"], c)
    assert len(out) == 1 and out[0].status == "needs_manual_review" and out[0].quote == ""


def test_full_pipeline_drops_hallucination_and_filters_ids():
    t = parse_transcript(TRANSCRIPT, "p1")
    assumptions = [Assumption(text="Invoices waste time"), Assumption(text="People will switch")]
    result = run_pipeline([t], assumptions, client())
    assert result.dropped_count == 1 and len(result.insights) == 2
    s = result.synthesis
    assert s.themes[0].insight_ids == ["p1-1"]
    assert s.assumptions[0].supporting_ids == ["p1-1"]  # compliment and ghost id excluded
    assert s.assumptions[1].follow_up_questions == ["When did you last switch tools?"]
    assert s.banner and "too few" in s.banner
    assert result.stats["calls"] >= 3


def test_founder_marks_survive_synthesis():
    t = parse_transcript(TRANSCRIPT, "p1")
    marked = [
        Assumption(text="Invoices waste time", founder_mark="supported"),
        Assumption(text="b"),
    ]
    assert run_pipeline([t], marked, client()).synthesis.assumptions[0].founder_mark == "supported"


def test_sample_size_banner_rule():
    assert "too few" in sample_size_banner(4)
    assert sample_size_banner(5) is None
    assert "%" not in sample_size_banner(1)


def test_synthesis_ignores_unverified_insights():
    unverified = Insight(
        id="a-1",
        interview_id="a",
        turn_id=1,
        quote="q q q",
        claim="c",
        evidence_type="past_behavior",
        strength="strong",
        verified=False,
    )
    calls = []

    def model(system, user):
        calls.append(system)
        return {"follow_ups": []}

    res = synthesize([unverified], [Assumption(text="x")], 6, client(model))
    assert res.banner is None and not any("synthesize" in c for c in calls)
