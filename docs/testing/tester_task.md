# Tester task: first use of Probe

Owner: Ishant (task 1). Two outside testers do this task. Testers are not on the team.

## Goal

Find out if a new user can finish the full Probe flow alone. Find where the user gets confused.
The test checks the product. It does not check the tester.

## Consent

Read this line to the tester before you start:

"I will watch and take notes on how you use Probe. I will not record your face or voice.
The data is synthetic. You can stop at any time."

Do not start until the tester says yes.

## Setup (observer)

1. Use demo mode. It needs no API key and sends nothing to the cloud.
2. Run `DEMO_MODE=true streamlit run probe/app/streamlit_app.py`.
3. Or open the hosted link: `<HOSTED_LINK_TO_BE_ADDED>`.
4. Open the app in a fresh browser tab. Make sure the first screen is Setup.
5. Give the tester only the task below. Do not explain the screens.
6. Start the stopwatch when the tester reads the task.

## Task text for the tester

You are a founder. You want to learn if freelancers lose time on invoices.
Use Probe to check your interview guide and your interviews. Export a report.
Say aloud what you think and what you do not understand.

## Steps the tester does alone

The observer does not help. If the tester is stuck for 2 minutes, note it and give one hint.

1. On Setup, click "Use sample assumptions". Click "Continue".
2. On Guide audit, click "Audit my guide". Read the flags. Accept, edit or reject each flag.
3. Click "Continue to upload". Click "Load sample data".
4. Click "Continue to blind-first".
5. On Blind-first, write one takeaway. Mark every assumption: supported, contradicted or unclear.
6. Click "Lock and reveal".
7. On Review, read each insight. Make a decision for each insight: accept, reject or edit.
8. If you reject or edit, write a one-line reason.
9. Click "Continue to report" when the button shows.
10. Download the Markdown report.

The task is done when the tester has the downloaded report.

## What the observer records

Stay silent. Write only what you see and hear.

- Time for each step (stopwatch, in seconds).
- Confusion moments: where the tester stops, re-reads or says "what does this mean".
- Errors: any message on screen, any click that does nothing.
- Quotes: exact words of the tester, with the step number.
- Hints given, and at which step.

After the task, ask 3 questions:

1. What did Probe do for you?
2. What did you not understand?
3. Would you trust the exported insights? Why?

## Results: tester A

Date: ______ Observer: ______ Mode: demo / hosted

| Step | Time (s) | Done alone (yes/no) | Confusion or error | Quote |
|------|----------|---------------------|--------------------|-------|
| 1 Setup | Not measured yet | | | |
| 2 Guide audit | Not measured yet | | | |
| 3 Upload | Not measured yet | | | |
| 4 Blind-first | Not measured yet | | | |
| 5 Review | Not measured yet | | | |
| 6 Report and export | Not measured yet | | | |

Total time: Not measured yet. Hints given: Not measured yet.

Answers to the 3 questions:

## Results: tester B

Date: ______ Observer: ______ Mode: demo / hosted

| Step | Time (s) | Done alone (yes/no) | Confusion or error | Quote |
|------|----------|---------------------|--------------------|-------|
| 1 Setup | Not measured yet | | | |
| 2 Guide audit | Not measured yet | | | |
| 3 Upload | Not measured yet | | | |
| 4 Blind-first | Not measured yet | | | |
| 5 Review | Not measured yet | | | |
| 6 Report and export | Not measured yet | | | |

Total time: Not measured yet. Hints given: Not measured yet.

Answers to the 3 questions:

## After the test

Copy only measured facts to the report. Do not estimate. If a value is missing, write "Not measured".
