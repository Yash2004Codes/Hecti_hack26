# Where the human decides

Probe proposes. The founder decides. No step accepts an insight for the founder.
This file lists each human decision point and the code that enforces it.

## Summary table

| Decision point | What the rule is | Code |
|----------------|------------------|------|
| Blind-first lock | The founder writes takeaways and marks before Probe runs | `probe/app/logic.py:blind_lock_problems`, `probe/app/streamlit_app.py:screen_blind` |
| Accept, reject, edit | Each insight needs a founder decision | `probe/app/logic.py:decide` |
| Override reason | Reject and edit need a one-line reason | `probe/app/logic.py:decide` |
| Bulk dismiss | Only compliment and hypothetical insights, with a confirm | `probe/app/logic.py:bulk_candidates`, `bulk_dismiss` |
| Manual-review items | The founder can only reject them | `probe/app/logic.py:decide` |
| Export gate | No export until every insight has a decision | `probe/app/logic.py:export_allowed` |
| Validated export | Only accepted or edited insights are exported | `probe/app/logic.py:validated` |

## Blind-first lock

The founder must write at least one takeaway. The founder must mark every assumption as
supported, contradicted or unclear. `blind_lock_problems` returns the list of missing items.
The "Lock and reveal" button stays disabled while the list is not empty.

Probe does not run the analysis before the lock. After the lock, the marks cannot change.
`_analyse` in `probe/app/streamlit_app.py` runs only after `apply_marks` and `s.locked = True`.
The review screen then shows the founder reading next to the agent reading
(`agreement_rows`, `agreement_summary` in `probe/app/logic.py`).

## Accept, reject, edit

Every insight starts as `pending`. The founder chooses accept, reject or edit in
`_insight_card` (`probe/app/streamlit_app.py`). The function `decide` applies the choice.
Undo returns the insight to `pending`.

An edit changes only the claim. The verbatim quote stays the same, because the quote is evidence.
`decide` always starts from Probe's original insight. An accept never keeps an old edit.

## One-line override reasons

Reject and edit are overrides. `decide` raises `DecisionError` if the reason is empty.
It also raises `DecisionError` if the reason has more than one line.
The reason is saved in `override_reason`. The report shows the reason.

## Bulk dismiss limits

Bulk dismiss helps the founder remove weak evidence fast. It has strict limits:

- It touches only pending insights of type compliment or hypothetical (`BULK_TYPES`).
- It needs a confirm checkbox. Without the confirm, `bulk_dismiss` raises `DecisionError`.
- It records `decision="rejected"` and the reason `bulk: compliment/hypothetical`.
- It never accepts an insight. It does not skip the export gate.

The UI is `_bulk_dismiss` in `probe/app/streamlit_app.py`. The confirm key depends on the
exact set of insights, so a changed set needs a new confirm.

## Manual-review items

If a model call fails after the retry, Probe makes an insight with
`status="needs_manual_review"` (`probe/core/extract.py`). It has no quote.
`decide` allows only reject or undo for these items. The Accept and Edit buttons are disabled.
The founder reads the turns and decides.

## Export gate

`export_allowed` returns true only when no insight is `pending`. The "Continue to report"
button shows only then. Until then, the screen shows "Export unlocks when every insight has a
decision." An empty run has no pending insight, so the founder can still export the report.

## The founder validates

`validated` returns only insights that are accepted or edited and also verified. Rejected and
pending insights do not enter the export. The agent never changes a decision.
The founder owns the result.
