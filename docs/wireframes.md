# Probe: Streamlit wireframes

Six screens behind a top stepper. A step unlocks only when the previous one is complete.

```
[1 Setup]--[2 Guide audit]--[3 Upload]--[4 Blind-first]--[5 Review]--[6 Report]
```

## 1. Setup
```
+----------------------------------------------------------------------+
| (1 Setup) - 2 Guide - 3 Upload - 4 Blind - 5 Review - 6 Report      |
+----------------------------------------------------------------------+
| Mode:  (o) Demo (no key, canned results)                             |
|        ( ) Cloud, free keys (Groq / Gemini)   [ GROQ_API_KEY  *** ]  |
|        ( ) Local Ollama (nothing leaves laptop) [ model: qwen2.5:7b ]|
|                                                                      |
| Interview guide (paste):                                             |
| +------------------------------------------------------------------+ |
| | 1. Tell me about the last time you ...                           | |
| +------------------------------------------------------------------+ |
| Assumptions to test (one per line):                                  |
| +------------------------------------------------------------------+ |
| | Students pay for X                                               | |
| | Teachers will adopt without training                             | |
| +------------------------------------------------------------------+ |
| Cloud mode: emails/phones are redacted before any call.              |
|                                                    [ Next: Audit > ] |
+----------------------------------------------------------------------+
```

## 2. Guide audit
```
+----------------------------------------------------------------------+
| 1 Setup - (2 Guide) - 3 Upload - ...                                 |
+----------------------------------------------------------------------+
| Original question          | Rewrite                  | Problem      |
|----------------------------+--------------------------+--------------|
| "Would you buy this?"      | "Tell me about the last  | hypothetical |
|                            |  time you paid for ..."  |              |
|   [Accept] [Edit] [Reject] |                          |              |
|----------------------------+--------------------------+--------------|
| "Don't you find X hard?"   | "How do you handle X?"   | leading      |
|   [Accept] [Edit] [Reject] |                          |              |
|----------------------------+--------------------------+--------------|
| "What did you do last      | (no change needed)       | ok           |
|  week?"                    |                          |              |
+----------------------------------------------------------------------+
| 2 of 3 decided                [ Download revised guide ]  [ Next > ] |
+----------------------------------------------------------------------+
```

## 3. Upload
```
+----------------------------------------------------------------------+
| 1 Setup - 2 Guide - (3 Upload) - ...                                 |
+----------------------------------------------------------------------+
| Drop transcripts here (.txt .md .vtt, multiple)  [ Browse files ]    |
| [ Load sample data ]                                                 |
|                                                                      |
| File          | Interview | Turns | Status                           |
|---------------+-----------+-------+----------------------------------|
| p1.txt        | p1        |  42   | OK (2 emails redacted)           |
| p2.vtt        | p2        |  58   | OK                               |
| p3.md         | p3        |   0   | ERROR: empty transcript, skipped |
+----------------------------------------------------------------------+
| 2 usable interviews                                 [ Next > ]       |
+----------------------------------------------------------------------+
```

## 4. Blind-first
```
+----------------------------------------------------------------------+
| 1 Setup - 2 Guide - 3 Upload - (4 Blind) - 5 Review - 6 Report       |
+----------------------------------------------------------------------+
| Write your own takeaways BEFORE seeing Probe's. Agent has not run.   |
| +------------------------------------------------------------------+ |
| | (your key takeaways, free text)                                  | |
| +------------------------------------------------------------------+ |
| Assumption                          | supported | contradicted | unclear |
|-------------------------------------+-----------+--------------+---------|
| Students pay for X                  |    ( )    |     ( )      |   ( )   |
| Teachers adopt without training     |    ( )    |     ( )      |   ( )   |
+----------------------------------------------------------------------+
| 1 of 2 assumptions marked, takeaways empty                           |
|                         [ Lock & reveal ]  (disabled until complete) |
+----------------------------------------------------------------------+
Lock saves your reading; only then extraction + verification run.
```

## 5. Review
```
+----------------------------------------------------------------------+
| 1 Setup - 2 Guide - 3 Upload - 4 Blind - (5 Review) - 6 Report       |
+----------------------------------------------------------------------+
| 7 of 12 resolved   [#######-----]                                    |
| (!) 3 unverifiable quotes dropped (not shown, not exported)          |
|                                                                      |
| Agreement: you vs Probe                                              |
| Assumption               | You          | Probe        | Match       |
| Students pay for X       | supported    | contradicted | DIFFERENT   |
| Teachers adopt           | unclear      | unclear      | same        |
|                                                                      |
| [ Bulk dismiss weak evidence (4) ]  compliment/hypothetical only     |
|   -> "Reject 4 insights? Reason: bulk: compliment/hypothetical"      |
|      [Confirm] [Cancel]                                              |
|                                                                      |
| +------------------------------------------------------------------+ |
| | Claim: Students split costs with roommates                       | |
| | "We just Venmo each other for it"                                | |
| |   p2, turn 14   [direct evidence]  strength: strong   [v verified]| |
| | [Accept] [Reject] [Edit]                                         | |
| | Override reason (required on edit/override): [______________]    | |
| +------------------------------------------------------------------+ |
| +------------------------------------------------------------------+ |
| | Claim: (needs_manual_review) model output invalid after retry    | |
| | No quote.  [!] needs manual review                               | |
| | [Reject]   (Accept / Edit unavailable)                           | |
| +------------------------------------------------------------------+ |
|                                                      [ Next > ]     |
+----------------------------------------------------------------------+
```
Next stays disabled until every insight has a decision.

## 6. Report
```
+----------------------------------------------------------------------+
| 1 Setup - 2 Guide - 3 Upload - 4 Blind - 5 Review - (6 Report)       |
+----------------------------------------------------------------------+
| (!) Only 3 interviews: too few to generalize. Counts only,           |
|     no percentages.                         (shown when < 5)         |
|                                                                      |
| Validated insights (founder-approved only)                           |
|  - Students split costs with roommates   "We just Venmo..." p2:14    |
|  - ...                                                               |
|                                                                      |
| Coverage matrix        p1   p2   p3                                  |
|  Students pay for X    [x]  [x]  [ ]                                 |
|  Teachers adopt        [ ]  [x]  [ ]   <- gap: no evidence           |
|                                                                      |
| Agreement summary: you and Probe agreed on 1 of 2 assumptions        |
| Run cost: 14 LLM calls, 38,200 tokens, 9 cache hits                  |
|                                                                      |
| [ Download Markdown ]  [ Download PDF ]                              |
|   (both disabled until every insight has a decision)                 |
+----------------------------------------------------------------------+
```
