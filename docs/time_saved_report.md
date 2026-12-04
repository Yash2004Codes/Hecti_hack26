# Time-saved report

Date: 2026-12-04. This report has only measured numbers.
If a number is not measured, the report says "Not measured".

## Claim status

No time-saved claim is possible now. The manual baseline is Not measured yet.
Without a baseline, Probe cannot show how much time it saves.

## Measured: Probe machine time

| Measure | Value |
|---------|-------|
| Interviews | 6 (synthetic, 208 turns) |
| Guide audit | 4.7 s |
| Pipeline | 80.3 s |
| Total analysis time | 85.0 s (4 of 6 interviews fully analysed) |

- This is machine time only. It does not include the founder.
- Source: `eval/results/latest.md`. Provider: Gemini free tier, `gemini-3.5-flash-lite`.
- A cache replay (demo mode) makes 0 calls.

## Comparison table

| Measure | Manual (no AI) | With Probe |
|---------|----------------|------------|
| Analysis time, 6 interviews | Not measured | 85.0 s (machine time) |
| Founder review time | Not measured | Not measured |
| Total founder time, 5 interviews | Not measured yet | Not measured yet |

The manual run and the Probe run must use the same 5 transcripts (`p1` to `p5`).
The machine time above is for 6 uploaded interviews. Of the 6 interviews, 4 were fully analysed. On p1 and p2 Gemini returned HTTP 500, and Probe marked them for manual review. The total time includes the failed calls. Do not compare it with a 5-interview manual time.

## How to measure

Follow the protocol in [docs/testing/baseline_timing.md](testing/baseline_timing.md).
The outside tester task is in [docs/testing/tester_task.md](testing/tester_task.md).

1. A person times the manual run with a stopwatch.
2. The same person times the Probe run, including the blind-first marks and the review.
3. Write the numbers in the table above.

## Limits

- The measured run used 6 synthetic interviews. It does not show the speed for real interviews.
- Free-tier delays and errors change the machine time.
- Even after a measurement, 5 interviews are one example. They do not prove a general gain.
