"""Eval harness: metric functions and an end-to-end run against a scripted fake model."""

import json

from eval.run_eval import (
    fabricated_variants,
    guide_metrics,
    hallucination_test,
    insight_metrics,
    main,
    match_insights,
    ratio,
    to_markdown,
    verdict_metrics,
    verifier_pass_rate,
)
from probe.config import Config
from probe.core.cache import Cache
from probe.core.ingest import parse_transcript
from probe.llm.client import AllProvidersFailed, LLMClient, Provider
from probe.schemas import Assumption, GuideFlag, Insight

TEXT = (
    "Interviewer: How do you handle invoices today?\n"
    "P1: I use a spreadsheet and it takes me about 2 hours every Friday.\n"
    "Interviewer: Would you pay for a tool?\n"
    "P1: Sure, that sounds like a great idea, I would love it.\n"
)
Q1 = "it takes me about 2 hours every Friday"
Q2 = "that sounds like a great idea, I would love it"


def g(turn, quote, ev="past_behavior", st="strong", iv="p1"):
    return {"interview_id": iv, "turn_id": turn, "quote": quote, "evidence_type": ev,
            "strength": st}  # fmt: skip


def p(turn, quote, status="ok", **kw):
    return {**g(turn, quote, **kw), "status": status}


def turns():
    return {"p1": parse_transcript(TEXT, "p1").turns}


def test_ratio_has_no_percent():
    assert ratio(17, 22) == "17/22 (0.77)"
    assert ratio(0, 0) == "0/0 (n/a)"


def test_match_exact_turn_and_one_to_one():
    pairs = match_insights([p(2, Q1), p(2, Q1)], [g(2, Q1)])
    assert pairs == [(0, 0)]


def test_match_fuzzy_within_one_turn_only():
    assert match_insights([p(3, Q1)], [g(2, Q1)]) == [(0, 0)]
    assert match_insights([p(4, Q1)], [g(2, Q1)]) == []
    assert match_insights([p(3, "totally unrelated words here")], [g(2, Q1)]) == []
    assert match_insights([p(2, Q1, status="ok")], [g(2, Q1, iv="p2")]) == []


def test_manual_review_excluded_from_precision():
    pred = [p(2, Q1), p(4, Q2, ev="compliment", st="weak"), p(1, "x", status="needs_manual_review")]
    gold = [g(2, Q1), g(4, Q2, ev="opinion", st="weak")]
    m = insight_metrics(pred, gold)
    assert m["manual_review"] == 1 and m["predicted"] == 2
    assert m["precision"] == "2/2 (1.00)" and m["recall"] == "2/2 (1.00)"
    assert m["evidence_type_accuracy"] == "1/2 (0.50)" and m["strength_accuracy"] == "2/2 (1.00)"


def test_verifier_pass_rate_ignores_manual_review():
    ok = Insight(id="a", interview_id="p1", turn_id=2, quote=Q1, claim="c",
                 evidence_type="opinion", strength="weak")  # fmt: skip
    review = ok.model_copy(update={"id": "b", "status": "needs_manual_review"})
    assert verifier_pass_rate([ok, review], 1)["pass_rate"] == "1/2 (0.50)"


def test_hallucination_catches_fakes_and_accepts_gold():
    gold = [g(2, Q1), g(4, Q2)]
    fakes = fabricated_variants(gold, turns())
    assert len(fakes) == 6
    out = hallucination_test(gold, turns())
    # appending 3 words to a long real quote can still pass the 90 fuzzy threshold (a
    # known verifier limit the eval reports), so only require most fakes to be caught.
    assert out["fabricated_total"] == 6 and out["fabricated_caught"] >= 5
    assert out["false_rejects"] == 0


def test_guide_metrics():
    flags = [
        GuideFlag(question="Would you pay for a tool?", problem_type="hypothetical", rewrite="r"),
        GuideFlag(question="Something else entirely", problem_type="leading", rewrite="r"),
    ]
    gold = [
        {"question": "Would you pay for a tool?", "problem_type": "hypothetical"},
        {"question": "Don't you hate invoices?", "problem_type": "leading"},
    ]
    m = guide_metrics(flags, gold)
    assert m["recall"] == "1/2 (0.50)" and m["extra_flags"] == 1
    assert m["problem_type_accuracy"] == "1/1 (1.00)"


def test_verdict_metrics():
    a = [Assumption(text="a", supporting_ids=["x"]), Assumption(text="b")]
    gold = [{"index": 1, "verdict": "supported"}, {"index": 2, "verdict": "mixed"}]
    assert verdict_metrics(a, gold)["agreement"] == "1/2 (0.50)"


def fake_model(system, user):
    if "audit" in system:
        return {"flags": [{"question": "Would you pay for a tool?",
                           "problem_type": "hypothetical", "rewrite": "Tell me about last time"}]}  # fmt: skip
    if "extract evidence" in system:
        return {"insights": [
            {"turn_id": 2, "quote": Q1, "claim": "2h weekly", "evidence_type": "past_behavior",
             "strength": "strong"},
            {"turn_id": 4, "quote": Q2, "claim": "likes it", "evidence_type": "compliment",
             "strength": "weak"},
            {"turn_id": 2, "quote": "we pay nine thousand euros", "claim": "invented",
             "evidence_type": "past_behavior", "strength": "strong"},
        ]}  # fmt: skip
    if "synthesize" in system:
        return {"themes": [], "coverage": [{"assumption_index": 1, "supporting_ids": ["p1-1"]}]}
    return {"follow_ups": []}


def make_client(model=fake_model, fail=False):
    def chat(provider, system, user, timeout):
        if fail:
            raise ValueError("boom")
        return json.dumps(model(system, user))

    return LLMClient(Config(), cache=Cache(), providers=[Provider("fake", "http://x", "m", "k")],
                     chat_fn=chat, sleep=lambda s: None)  # fmt: skip


def make_data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "p1.txt").write_text(TEXT, encoding="utf-8")
    (d / "guide.md").write_text("1. Would you pay for a tool?\n", encoding="utf-8")
    (d / "assumptions.json").write_text(json.dumps({"assumptions": ["Invoices cost time"]}))
    gold = {
        "assumptions": [{"index": 1, "text": "t", "verdict": "supported"}],
        "guide_bad_questions": [{"question": "Would you pay for a tool?",
                                 "problem_type": "hypothetical"}],
        "insights": [g(2, Q1), g(4, Q2, ev="compliment", st="weak")],
    }  # fmt: skip
    (d / "gold.json").write_text(json.dumps(gold), encoding="utf-8")
    return d


def test_main_end_to_end(tmp_path):
    d, out = make_data(tmp_path), tmp_path / "out"
    assert main(["--data", str(d), "--out", str(out)], client=make_client()) == 0
    assert (out / "latest.json").exists() and (out / "latest.md").exists()
    assert len(list(out.glob("eval_*.json"))) == 1
    raw = (out / "latest.json").read_text(encoding="utf-8")
    assert "spreadsheet" not in raw and "great idea" not in raw and "Friday" not in raw
    r = json.loads(raw)
    assert r["status"] == "ok"
    assert r["insights"]["precision"] == "2/2 (1.00)" and r["verifier"]["dropped"] == 1
    assert r["hallucination"]["false_rejects"] == 0
    assert r["verdicts"]["agreement"] == "1/1 (1.00)"
    assert r["guide"]["recall"] == "1/1 (1.00)" and r["stats"]["calls"] > 0
    assert "%" not in (out / "latest.md").read_text(encoding="utf-8")


def test_main_no_guide_skips_audit(tmp_path):
    d, out = make_data(tmp_path), tmp_path / "out"
    assert main(["--data", str(d), "--out", str(out), "--no-guide"], client=make_client()) == 0
    assert "guide" not in json.loads((out / "latest.json").read_text())


def test_main_all_providers_failed(tmp_path):
    d, out = make_data(tmp_path), tmp_path / "out"
    assert main(["--data", str(d), "--out", str(out)], client=make_client(fail=True)) == 1
    r = json.loads((out / "latest.json").read_text())
    assert r["status"] == "needs_manual_review" and r["error"] == AllProvidersFailed.__name__
    assert "needs_manual_review" in to_markdown(r)


def test_answered_by_never_claims_an_unused_provider():
    from eval.run_eval import answered_by

    chain = ["gemini:gemini-3.5-flash", "ollama:qwen2.5:7b"]
    assert answered_by(chain, {"calls": 3, "fallbacks": 0, "errors": []}) == chain[0]
    assert answered_by(chain, {"calls": 3, "fallbacks": 1, "errors": []}).startswith("mixed")
    assert answered_by(chain, {"calls": 3, "fallbacks": 0, "errors": ["x"]}).startswith("mixed")
    assert answered_by(chain, {"calls": 0}).startswith("cache only")
