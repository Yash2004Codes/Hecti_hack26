"""Drive the real Streamlit app through all six steps with a scripted fake model."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from probe.core.ingest import parse_transcript
from tests.test_pipeline import TRANSCRIPT, client

APP = str(Path(__file__).resolve().parents[1] / "probe" / "app" / "streamlit_app.py")


def start() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["_client"] = client()
    at.session_state["_client_mode"] = "test"
    return at.run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_steps_are_locked_until_prerequisites():
    at = start()
    assert not at.exception
    assert [b.disabled for b in at.button if b.key and b.key.startswith("nav")] == [
        False,
        True,
        True,
        True,
        True,
        True,
    ]
    button(at, "Continue").click().run()
    assert at.warning[0].value.startswith("Add at least one assumption")


def test_full_flow_blind_first_review_and_export_gate():
    at = start()
    at.text_area[0].input("Invoices waste time\nPeople will switch").run()
    button(at, "Continue").click().run()
    assert at.session_state["step"] == 1

    at.text_area[0].input("1. Would you pay?").run()
    button(at, "Audit my guide").click().run()
    assert at.session_state["flags"][0].problem_type == "hypothetical"
    button(at, "Accept").click().run()
    assert at.session_state["flags"][0].decision == "accepted"
    button(at, "Continue to upload").click().run()

    at.session_state["transcripts"] = [parse_transcript(TRANSCRIPT, "p1")]
    at.run()
    assert any("too few to generalize" in w.value for w in at.warning)
    button(at, "Continue to blind-first").click().run()

    # Nothing has been analysed yet and Lock is disabled until the founder commits.
    assert at.session_state["result"] is None
    assert button(at, "Lock and reveal").disabled
    at.text_area[0].input("They hate invoicing").run()
    at.radio[0].set_value("supported").run()
    at.radio[1].set_value("unclear").run()
    button(at, "Lock and reveal").click().run()
    assert not at.exception
    assert at.session_state["locked"] and at.session_state["step"] == 4
    assert at.session_state["assumptions"][0].founder_mark == "supported"

    insights = at.session_state["insights"]
    assert len(insights) == 2  # hallucinated quote dropped
    assert any("1 unverifiable insight(s) dropped" in i.value for i in at.info)
    assert not any(b.label == "Continue to report" for b in at.button)

    # Reject without a reason is refused; accept + bulk dismiss resolves everything.
    button(at, "Reject").click().run()
    assert any("one-line reason" in e.value for e in at.error)
    next(b for b in at.button if b.key == "acc0").click().run()
    at.checkbox[0].check().run()
    button(at, "Bulk dismiss").click().run()
    decisions = [i.decision for i in at.session_state["insights"]]
    assert decisions == ["accepted", "rejected"]
    assert at.session_state["insights"][1].override_reason == "bulk: compliment/hypothetical"

    button(at, "Continue to report").click().run()
    assert not at.exception and at.session_state["step"] == 5
    assert at.metric[0].label == "Validated insights"
    assert at.metric[0].value == "1"


def test_analysis_failure_shows_error_and_never_guesses():
    from probe.config import Config
    from probe.core.cache import Cache
    from probe.llm.client import LLMClient, TransientError
    from tests.test_pipeline import PROVIDER

    def down(provider, system, user, timeout):
        raise TransientError("503")

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["_client"] = LLMClient(
        Config(), cache=Cache(), providers=[PROVIDER], chat_fn=down, sleep=lambda s: None
    )
    at.session_state["_client_mode"] = "test"
    at.run()
    at.text_area[0].input("Invoices waste time").run()
    button(at, "Continue").click().run()
    at.session_state["transcripts"] = [parse_transcript(TRANSCRIPT, "p1")]
    at.session_state["step"] = 3
    at.run()
    at.text_area[0].input("a takeaway").run()
    at.radio[0].set_value("supported").run()
    button(at, "Lock and reveal").click().run()
    assert not at.exception
    # Extraction failures become needs_manual_review items, never fabricated insights.
    items = at.session_state["insights"]
    assert items and all(i.status == "needs_manual_review" and i.quote == "" for i in items)
    assert any("needs manual review" in m.value for m in at.markdown)


def reveal(at: AppTest) -> AppTest:
    at.text_area[0].input("Invoices waste time\nPeople will switch").run()
    button(at, "Continue").click().run()
    at.session_state["transcripts"] = [parse_transcript(TRANSCRIPT, "p1")]
    at.session_state["step"] = 3
    at.run()
    at.text_area[0].input("They hate invoicing").run()
    at.radio[0].set_value("supported").run()
    at.radio[1].set_value("unclear").run()
    return button(at, "Lock and reveal").click().run()


def test_blind_reading_cannot_be_redone_after_reveal():
    at = reveal(start())
    at.session_state["step"] = 0
    at.run()
    assert at.text_area[0].disabled
    at.session_state["step"] = 2
    at.run()
    assert button(at, "Clear transcripts").disabled
    assert not any(b.label == "Add uploaded files" for b in at.button)
    at.session_state["step"] = 3
    at.run()
    assert at.session_state["locked"] and at.text_area[0].disabled
    assert not any(b.label == "Lock and reveal" for b in at.button)


def test_accept_after_edit_restores_probe_claim():
    at = reveal(start())
    original = at.session_state["insights"][0].claim
    at.text_input(key="reason0_0").input("too strong").run()
    at.text_input(key="claim0_0").input("My wording").run()
    next(b for b in at.button if b.key == "edit0").click().run()
    assert at.session_state["insights"][0].decision == "edited"
    next(b for b in at.button if b.key == "acc0").click().run()
    ins = at.session_state["insights"][0]
    assert ins.decision == "accepted" and ins.claim == original and ins.override_reason is None


def test_text_survives_repeated_edits_and_step_changes():
    at = start()
    at.text_area[0].input("A").run()
    at.text_area[0].input("A\nB").run()
    assert at.session_state["assumptions_text"] == "A\nB"
    button(at, "Continue").click().run()
    at.text_area[0].input("guide v1").run()
    at.text_area[0].input("guide v2").run()
    button(at, "Skip to upload").click().run()
    at.session_state["step"] = 1
    at.run()
    assert at.text_area[0].value == "guide v2"


def test_report_stats_are_per_run_snapshot():
    at = reveal(start())
    for n in range(len(at.session_state["insights"])):
        at.text_input(key=f"reason{n}_0").input("not useful").run()
        next(b for b in at.button if b.key == f"rej{n}").click().run()
    button(at, "Continue to report").click().run()
    assert at.metric[1].value == str(at.session_state["result"].stats["calls"])


def test_edit_boxes_get_fresh_keys_after_decisions_and_reaudit():
    at = reveal(start())
    at.text_input(key="reason0_0").input("too strong").run()
    at.text_input(key="claim0_0").input("My wording").run()
    next(b for b in at.button if b.key == "edit0").click().run()
    next(b for b in at.button if b.key == "acc0").click().run()
    keys = {t.key for t in at.text_input}
    assert "reason0_2" in keys and "claim0_2" in keys and "reason0_0" not in keys
    assert at.text_input(key="claim0_2").value == at.session_state["originals"]["p1-1"].claim
    assert at.text_input(key="reason0_2").value == ""

    at.session_state["step"] = 1
    at.run()
    at.text_area[0].input("1. Would you pay?").run()
    button(at, "Audit my guide").click().run()
    assert at.text_input(key="flag_edit1_0").value.startswith("Tell me")
    button(at, "Audit my guide").click().run()
    assert {t.key for t in at.text_input} == {"flag_edit2_0"}


def test_sample_buttons_fill_exact_sample_text():
    from probe.app.logic import load_sample_dir
    from probe.app.streamlit_app import SAMPLE_DIR

    sample = load_sample_dir(SAMPLE_DIR)
    at = start()
    button(at, "Use sample assumptions").click().run()
    assert at.session_state["assumptions_text"] == "\n".join(sample["assumptions"])
    button(at, "Continue").click().run()
    button(at, "Use sample guide").click().run()
    assert at.session_state["guide_text"] == sample["guide"]
    assert at.text_area[0].value == sample["guide"]
