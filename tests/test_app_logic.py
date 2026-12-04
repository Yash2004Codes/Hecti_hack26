"""Rules behind the Streamlit app: decisions, export gate, bulk dismiss, blind-first, report."""

import json

import pytest

from probe.app import logic
from probe.core.ingest import EmptyTranscriptError
from probe.core.synthesize import SynthesisResult
from probe.llm.client import AllProvidersFailed, DemoCacheMiss
from probe.schemas import Assumption, GuideFlag, Insight


def ins(n: int, etype: str = "past_behavior", **kw) -> Insight:
    base = {
        "id": f"p1-{n}",
        "interview_id": "p1",
        "turn_id": n,
        "quote": "I use a spreadsheet every Friday",
        "claim": f"claim {n}",
        "evidence_type": etype,
        "strength": "strong" if etype == "past_behavior" else "weak",
        "verified": True,
    }
    return Insight(**{**base, **kw})


def manual() -> Insight:
    return ins(9, "opinion", quote="", verified=False, status="needs_manual_review")


# ---------------------------------------------------------------- decisions


def test_accept_needs_no_reason_and_never_stores_one():
    assert logic.decide(ins(1), "accepted").decision == "accepted"
    assert logic.decide(ins(1), "accepted", "leftover text").override_reason is None


@pytest.mark.parametrize("decision", ["rejected", "edited"])
def test_overrides_need_a_one_line_reason(decision):
    with pytest.raises(logic.DecisionError, match="reason"):
        logic.decide(ins(1), decision, "  ", "new claim")
    with pytest.raises(logic.DecisionError, match="one line"):
        logic.decide(ins(1), decision, "a\nb", "new claim")


def test_edit_changes_claim_never_quote():
    out = logic.decide(ins(1), "edited", "wording too strong", "Uses a spreadsheet weekly")
    assert out.claim == "Uses a spreadsheet weekly" and out.quote == ins(1).quote
    assert out.override_reason == "wording too strong"
    with pytest.raises(logic.DecisionError):
        logic.decide(ins(1), "edited", "why", "   ")


def test_manual_review_items_can_only_be_rejected():
    with pytest.raises(logic.DecisionError, match="only be rejected"):
        logic.decide(manual(), "accepted")
    with pytest.raises(logic.DecisionError):
        logic.decide(manual(), "edited", "r", "c")
    assert logic.decide(manual(), "rejected", "read it myself").decision == "rejected"


def test_undo_clears_reason():
    rejected = logic.decide(ins(1), "rejected", "not relevant")
    out = logic.decide(rejected, "pending")
    assert out.decision == "pending" and out.override_reason is None


# ---------------------------------------------------------------- export gate and bulk


def test_export_blocked_until_every_insight_decided():
    items = [ins(1), ins(2)]
    assert not logic.export_allowed(items)
    assert logic.export_allowed([])  # an analysed run with no insights may still export
    items[0] = logic.decide(items[0], "accepted")
    assert not logic.export_allowed(items) and logic.progress(items) == (1, 2)
    items[1] = logic.decide(items[1], "rejected", "off topic")
    assert logic.export_allowed(items) and logic.progress(items) == (2, 2)


def test_bulk_dismiss_only_pending_compliment_and_hypothetical():
    items = [
        ins(1),
        ins(2, "compliment"),
        ins(3, "hypothetical"),
        ins(4, "opinion"),
        logic.decide(ins(5, "compliment"), "accepted"),
    ]
    assert [i.id for i in logic.bulk_candidates(items)] == ["p1-2", "p1-3"]
    with pytest.raises(logic.DecisionError, match="confirmation"):
        logic.bulk_dismiss(items, confirmed=False)
    out = logic.bulk_dismiss(items, confirmed=True)
    assert [i.decision for i in out] == ["pending", "rejected", "rejected", "pending", "accepted"]
    assert out[1].override_reason == logic.BULK_REASON and logic.is_bulk_rejected(out[1])
    assert not logic.export_allowed(out)  # never bypasses the gate


def test_validated_excludes_rejected_and_unverified():
    items = [
        logic.decide(ins(1), "accepted"),
        logic.decide(ins(2), "edited", "r", "c"),
        logic.decide(ins(3), "rejected", "r"),
        logic.decide(ins(4, verified=False), "accepted"),
    ]
    assert [i.id for i in logic.validated(items)] == ["p1-1", "p1-2"]


# ---------------------------------------------------------------- guide audit


def test_guide_flag_decisions_and_revised_guide():
    flag = GuideFlag(question="Would you pay?", problem_type="hypothetical", rewrite="When...?")
    assert logic.decide_flag(flag, "accepted").decision == "accepted"
    edited = logic.decide_flag(flag, "edited", "Tell me about the last tool you paid for.")
    assert edited.rewrite.startswith("Tell me")
    with pytest.raises(logic.DecisionError):
        logic.decide_flag(flag, "edited", "")
    guide = "1. Would you pay?\n2. How do you work?"
    assert logic.revised_guide(guide, [edited])[0].startswith("1. Tell me about the last tool")
    assert logic.revised_guide(guide, [logic.decide_flag(flag, "rejected")]) == (guide, [])


# ---------------------------------------------------------------- blind-first


def test_parse_assumptions_strips_bullets_and_numbers():
    out = logic.parse_assumptions("- Students pay\n\n2. Teachers care\n* Parents decide\n")
    assert [a.text for a in out] == ["Students pay", "Teachers care", "Parents decide"]
    keep = logic.parse_assumptions("50 euros a month is fine\n3) 2 hours lost weekly")
    assert [a.text for a in keep] == ["50 euros a month is fine", "2 hours lost weekly"]


def test_blind_lock_requires_takeaway_and_every_mark():
    assert len(logic.blind_lock_problems("", {}, 2)) == 2
    assert "missing: 2" in logic.blind_lock_problems("t", {0: "supported"}, 2)[0]
    assert logic.blind_lock_problems("t", {0: "supported", 1: "unclear"}, 2) == []
    marked = logic.apply_marks([Assumption(text="a")], {0: "contradicted"})
    assert marked[0].founder_mark == "contradicted"


def test_max_step_gates_review_behind_lock_and_analysis():
    assert logic.max_step(False, True, True, True) == 0
    assert logic.max_step(True, False, False, False) == 2
    assert logic.max_step(True, True, True, False) == 3
    assert logic.max_step(True, True, False, True) == 3
    assert logic.max_step(True, True, True, True) == 5


# ---------------------------------------------------------------- reveal and report


def test_agreement_counts_without_percentages():
    a = [
        Assumption(text="A", founder_mark="supported", supporting_ids=["p1-1"]),
        Assumption(text="B", founder_mark="supported", contradicting_ids=["p1-2"]),
        Assumption(text="C", founder_mark="unclear"),
    ]
    rows = logic.agreement_rows(a)
    assert [r["agent"] for r in rows] == ["supported", "contradicted", "no evidence"]
    assert [r["match"] for r in rows] == ["agree", "differ", "agree"]
    summary = logic.agreement_summary(a)
    assert "2 of 3" in summary and "%" not in summary


def test_coverage_matrix_uses_validated_evidence_only():
    items = [
        logic.decide(ins(1), "accepted"),
        logic.decide(ins(2, interview_id="p2"), "rejected", "r"),
    ]
    a = [Assumption(text="A", supporting_ids=["p1-1"], contradicting_ids=["p1-2"])]
    assert logic.coverage_matrix(a, items, ["p1", "p2"]) == [
        {"assumption": "A", "p1": "+", "p2": ""}
    ]


def test_friendly_errors_cover_required_states():
    assert "Empty transcript" in logic.friendly_error(EmptyTranscriptError("p1: no text"))
    assert "Demo mode" in logic.friendly_error(DemoCacheMiss("x"))
    assert "No model" in logic.friendly_error(AllProvidersFailed("no providers configured"))
    assert "rate limit or offline" in logic.friendly_error(AllProvidersFailed("all failed"))


def synthesis(n_interviews: int = 1) -> SynthesisResult:
    from probe.core.synthesize import sample_size_banner

    return SynthesisResult(
        themes=[],
        assumptions=[
            Assumption(text="A", founder_mark="supported", supporting_ids=["p1-1"]),
            Assumption(text="B", founder_mark="unclear", follow_up_questions=["When did...?"]),
        ],
        interview_count=n_interviews,
        banner=sample_size_banner(n_interviews),
    )


def test_report_has_only_validated_insights_and_honest_counts():
    items = logic.bulk_dismiss(
        [
            logic.decide(ins(1), "accepted"),
            ins(2, "compliment", claim="Loves it"),
            logic.decide(ins(3, claim="Secret"), "rejected", "wrong"),
        ],
        confirmed=True,
    )
    stats = {"calls": 4, "cache_hits": 1, "total_tokens": 900}
    md = logic.report_markdown(items, synthesis(), ["p1"], 2, stats, "People hate invoices")
    assert "claim 1" in md and "Loves it" not in md and "Secret" not in md
    assert "too few to generalize" in md and "%" not in md
    assert "Bulk-dismissed (compliment/hypothetical): 1" in md
    assert "Rejected by you: 1" in md and "dropped before review: 2" in md
    assert "Model calls: 4" in md and "When did...?" in md and "People hate invoices" in md
    assert "`p1` turn 1" in md


def test_report_pdf_renders_non_latin_text():
    md = logic.report_markdown(
        [logic.decide(ins(1, claim="Café ± “quotes” 日本"), "accepted")],
        synthesis(6),
        [f"p{n}" for n in range(1, 7)],
        0,
        {},
    )
    assert "too few" not in md
    pdf = logic.report_pdf(md)
    assert pdf.startswith(b"%PDF") and len(pdf) > 500


def test_load_sample_dir(tmp_path):
    assert logic.load_sample_dir(tmp_path / "missing")["transcripts"] == []
    (tmp_path / "p1.txt").write_text("Interviewer: hi\nP1: hello there friend", encoding="utf-8")
    (tmp_path / "guide.md").write_text("1. Would you pay?", encoding="utf-8")
    (tmp_path / "README.md").write_text("About this data", encoding="utf-8")
    (tmp_path / "assumptions.json").write_text(json.dumps([{"text": "A"}, "B"]), encoding="utf-8")
    out = logic.load_sample_dir(tmp_path)
    assert [p.name for p in out["transcripts"]] == ["p1.txt"]
    assert out["guide"].startswith("1.") and out["assumptions"] == ["A", "B"]


def test_report_agreement_uses_only_validated_evidence():
    items = [logic.decide(ins(1), "rejected", "misread")]
    a = [Assumption(text="A", founder_mark="supported", supporting_ids=["p1-1"])]
    syn = SynthesisResult(themes=[], assumptions=a, interview_count=1, banner=None)
    md = logic.report_markdown(items, syn, ["p1"], 0, {})
    assert "| A | supported | no evidence | differ |" in md
    assert "no validated evidence yet" in md


def test_md_escape_neutralises_links_html_and_directives():
    out = logic.md_escape("[click](javascript:alert(1)) <b>x</b> :red[boom] **bold**\nline")
    assert "\n" not in out
    for raw in ("](", "<b>", ":red[", "**"):
        assert raw not in out
    assert out.startswith("\\[click\\]\\(javascript")


def test_review_filter_views():
    strong, weak = logic.decide(ins(1), "accepted"), ins(2, "compliment")
    assert logic.in_view(strong, "All") and logic.in_view(weak, "All")
    assert not logic.in_view(strong, "Pending") and logic.in_view(weak, "Pending")
    assert logic.in_view(strong, "Strong evidence") and not logic.in_view(weak, "Strong evidence")
    assert logic.in_view(manual(), "Weak evidence") and not logic.in_view(strong, "Weak evidence")


def test_review_order_strong_then_weak_then_manual():
    items = [manual(), ins(1, "compliment"), ins(2), ins(3, "hypothetical"), ins(4)]
    assert logic.review_order(items) == [2, 4, 1, 3, 0]


def test_revised_guide_matches_curly_quotes_and_reports_misses():
    curly = "1. Don’t you hate late payers?\n2. Other?"
    hit = GuideFlag(
        question="Don't you hate late payers?",
        problem_type="leading",
        rewrite="Tell me about the last late payment.",
        decision="accepted",
    )
    miss = hit.model_copy(update={"question": "Not in the guide?"})
    text, missing = logic.revised_guide(curly, [hit, miss])
    assert text == "1. Tell me about the last late payment.\n2. Other?"
    assert missing == ["Not in the guide?"]


def test_parse_assumptions_redacts_contact_details():
    out = logic.parse_assumptions("Ask jo@example.com or +33 6 12 34 56 78 about pricing")
    assert "example.com" not in out[0].text and "12 34" not in out[0].text


def test_report_escapes_injected_markdown():
    evil = logic.decide(ins(1, claim="![x](https://evil.example/?d=1)\n# Fake"), "accepted")
    md = logic.report_markdown(
        [evil], synthesis(6), [f"p{n}" for n in range(1, 7)], 0, {}, "[a](b)"
    )
    assert "![x](" not in md and "\n# Fake" not in md and "[a](b)" not in md
    pdf_text = logic.MD_UNESCAPE_RE.sub(r"\1", md)
    assert "![x](https://evil.example/?d=1)" in pdf_text  # PDF shows the plain text


def test_report_counts_unanalysed_interviews_honestly():
    ids = [f"p{n}" for n in range(1, 7)]
    items = [
        logic.decide(ins(1), "accepted"),
        logic.decide(manual().model_copy(update={"interview_id": "p2"}), "rejected", "read it"),
    ]
    md = logic.report_markdown(items, synthesis(6), ids, 0, {})
    assert (
        "Interviews fully analysed: 5" in md
        and "Not fully analysed (read these yourself): p2" in md
    )
    assert "Rejected by you: 0" in md
    assert "| n/a |" in md
    items[0] = items[0].model_copy(update={"interview_id": "p1"})
    two_gaps = items + [manual().model_copy(update={"interview_id": "p3", "decision": "rejected"})]
    assert "too few to generalize" in logic.report_markdown(two_gaps, synthesis(6), ids, 0, {})


def test_report_marks_not_blind_after_an_earlier_reveal():
    md = logic.report_markdown([], synthesis(6), ["p1"], 0, {}, "t", blind=False)
    assert "Not blind" in md and "You (not blind)" in md and "after an earlier reveal" in md
