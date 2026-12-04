# Devpost draft: Probe

Status: draft. Replace the placeholders before you submit.

## Title

Probe

## Tagline

Probe audits your customer interviews. Each insight has a quote that Python checks, and you decide.

## Inspiration

Founders talk to customers and then read what they want to hear. They ask leading questions.
They count compliments as proof. We built Probe to show the evidence and to keep the founder in
charge of the decision.

## What it does

1. Probe audits the interview guide for leading and hypothetical questions.
2. Probe extracts insights from the transcripts. Each insight has a verbatim quote, an
   interview id and a turn id.
3. A Python verifier checks each quote. Probe drops unverified insights and reports the count.
4. The founder writes a reading first (blind-first). Then Probe shows its own reading.
5. Probe lists the assumptions that have no evidence.
6. The founder decides on each insight. Probe exports only the insights that the founder
   validated.

## How we built it

- Python 3.11, Streamlit, Pydantic v2, the openai SDK, rapidfuzz and pytest.
- Free tiers only at runtime: Google AI Studio Gemini (used), Groq and Ollama (supported).
- A SQLite cache keyed by sha256. Temperature 0. A counter for calls and tokens.
- Email and phone redaction before any cloud call. A local-only mode with Ollama.
- We built it with Claude Code (Claude Opus 5.5 and Claude Sonnet 5.5). See `docs/ai_disclosure.md`.

## Challenges

- Free-tier limits. Google gave 20 requests per day for each model on `gemini-3.5-flash`.
  Two other models returned HTTP 404 for our key. We now set `GEMINI_MODEL` in `.env`.
- A verifier leak. The verifier caught 120 of 129 fabricated quotes. 9 passed, because invented
  words added to a long real quote can still pass the fuzzy rule (score 90 or more).
- Gemini returned HTTP 500 on 2 chunks. Probe marked those items `needs_manual_review`.
  It did not guess.

## Accomplishments (measured on 2026-12-04)

Eval: 6 synthetic interviews, 208 turns, 4 assumptions, `gemini-3.5-flash-lite`.

- Verifier pass rate: 23/23. Gold quotes wrongly rejected: 0.
- Insight precision: 18/23. Insight recall: 18/43.
- Evidence-type accuracy: 17/18.
- Guide bad-question recall: 4/4. Problem type: 4/4. Extra flags: 0.
- 20 model calls. 85.0 s total wall time. Of the 6 interviews, 4 were fully analysed. On p1 and p2 Gemini returned HTTP 500, and Probe marked them for manual review. The total time includes the failed calls.
- The demo cache replays with 0 calls and identical metrics.

## What we learned

- A verified quote proves the words exist. It does not prove the claim is right.
- Recall is low (18/43), and the assumption verdict agreement is 1/4. The founder must review.
- A fuzzy match needs a stricter rule for long quotes.
- Manual-review status is better than a guess.

## What is next

- Close the 9/129 verifier leak.
- Improve recall and assumption verdicts.
- Test Groq and Ollama.
- Measure the manual baseline and run the outside testers. Not measured yet.

## Built with

Python, Streamlit, Pydantic, openai SDK, rapidfuzz, SQLite, pytest, Google AI Studio (Gemini free
tier), Groq, Ollama, Claude Code, Playwright, ffmpeg, Graphviz.

## Links

- Demo video: <VIDEO_LINK> (local file: `docs/demo/probe_demo.mp4`, 87 s)
- Repository: <REPO_LINK>
- Architecture: `docs/architecture.png`

![Architecture](architecture.png)
