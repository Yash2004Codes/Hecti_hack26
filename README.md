# Probe

A customer-discovery auditor for early-stage founders. Probe audits your interview guide, extracts insights that are each backed by a verbatim quote (checked by plain Python, not the model), makes you commit to your own reading **before** it shows its own, and exports only insights you validated.

The agent proposes. The founder decides which insights are true, which assumptions survive, and what to build next.

## Quick start (no key needed: demo mode)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
DEMO_MODE=true streamlit run probe/app/streamlit_app.py
```

Or `docker compose up` and open http://localhost:8501 (demo mode is the default there).

## Run with your own free keys

1. `cp .env.example .env` and fill in `GROQ_API_KEY` and/or `GEMINI_API_KEY` (both have free tiers).
2. `python scripts/check_providers.py` sends one JSON call to each provider to confirm it works.
3. CLI: `python -m probe.cli -t data/sample/p1.txt -a "Students pay for X" --guide data/sample/guide.md`

## Offline / private mode (Ollama)

Install [Ollama](https://ollama.com), pull a model (`ollama pull qwen2.5:7b`), then run with `--local` (CLI) or the local-only toggle (app). Nothing leaves your laptop.

## How it works

Transcripts are parsed into numbered turns and emails/phones are redacted before any model call. The model proposes insights; `core/verify.py` keeps one only if its quote is found in the cited interviewee turn (normalized match or fuzzy score of 90 or more). Unverifiable insights are dropped and counted. Providers are tried in order (Groq, Gemini, Ollama) with backoff and one JSON repair retry; if everything fails the item is marked `needs_manual_review`. Replies are cached in SQLite.

## Honest limits

- Fewer than 5 interviews shows a "too few to generalize" banner. Probe never computes percentages.
- Quotes under 3 words are rejected as too short to be evidence.
- Speaker detection relies on `Name:` prefixes; unlabeled transcripts are split by paragraph.
- Redaction covers emails and phone numbers only, not names or addresses. Use synthetic or consented transcripts.
- Free-tier limits and model names change; check them before relying on a provider.

## Project structure

`probe/schemas.py` shared types · `probe/llm/client.py` provider chain · `probe/core/` ingest, guide audit, extract, verify, synthesize, cache · `probe/pipeline.py` orchestration · `probe/cli.py` command line · `tests/` pytest suite · `docs/` disclosure and reports.

## Development

```bash
pytest && ruff check . && black --check .
```

## Team task list

One owner per deliverable. Tick a box when the task is merged. Never commit `.env` or any key.

### Yash: agent core and reliability
- [x] 1. Repo scaffold: `.gitignore`, `.env.example`, MIT license, `CLAUDE.md`, README, CI with secret scan
- [x] 2. `schemas.py` and `config.py`; schemas frozen (tell the team before changing a field)
- [ ] 3. Test each provider with one JSON call (`python scripts/check_providers.py`); record free-tier limits with the date for Ishant. Groq done; limits still to record
- [x] 4. `llm/client.py`: provider chain, backoff, one JSON repair retry, temperature 0, call and token counter
- [x] 5. `core/ingest.py`: txt, md, vtt parsing, chunking, email and phone redaction
- [x] 6. `core/guide_audit.py`
- [x] 7. `core/extract.py`
- [x] 8. `core/verify.py`: normalized and fuzzy (90 or more) match inside the cited turn, drop and count unverified
- [x] 9. Verifier test that rejects a hallucinated quote
- [x] 10. `core/synthesize.py`: themes, coverage, "what you did not hear", sample-size rule
- [x] 11. SQLite cache, local-only (Ollama) switch, demo mode
- [x] 12. pytest suite (simulated 429, bad JSON, fallback, cache) and CI green
- [ ] 13. Dockerfile and compose (written, not yet built); precompute and commit `data/sample/demo_cache.json`
- [ ] 14. Fix tester bugs, scan git history for keys, tag a release, submit on Devpost

### Qeyam: app, UX, video, diagram
- [ ] 1. Wireframe the 6 screens: setup, guide audit, upload, blind-first, review, report
- [ ] 2. Streamlit shell with stepper and session state, calling the real core
- [ ] 3. Guide-audit screen: original beside rewrite, accept, edit, reject
- [ ] 4. Upload screen with a "load sample data" button
- [ ] 5. Blind-first screen: takeaways and marks lock before Reveal works
- [ ] 6. Review screen: insight cards (claim, quote with turn id, evidence badge, strength, verified tick), accept, reject, edit, override reason, progress counter
- [ ] 7. "Bulk dismiss weak evidence": compliment and hypothetical insights only, with a count and confirm, recorded as `rejected` with reason "bulk: compliment/hypothetical", counted separately in the report
- [ ] 8. Disable export until every insight is resolved
- [ ] 9. Report page: validated insights, coverage matrix, agreement summary, sample-size banner, calls counter, Markdown and PDF export
- [ ] 10. Error states: rate limit, model offline, empty transcript, N unverifiable insights dropped; `needs_manual_review` items can only be rejected
- [ ] 11. Sit with the outside testers, watch silently, note every confusing moment, then polish
- [ ] 12. Export the architecture diagram as a clean PNG
- [ ] 13. Record the 3-minute demo and upload it; check it plays logged out

### Ishant: data, evaluation, documents
- [ ] 1. Recruit 2 outside testers (not on the team) and write their exact task
- [ ] 2. 6 synthetic transcripts for one fictional product with planted traps (leading questions, compliments, hypotheticals, one clear past behavior with a number, one contradiction). Synthetic or consented only, never real people's data
- [ ] 3. Interview guide with 4 deliberately bad questions, plus `assumptions.json`
- [ ] 4. Time the manual baseline with a stopwatch on 5 transcripts, no AI (needs task 2)
- [ ] 5. Gold answers: correct insights, evidence types, assumption verdicts (`gold.json`)
- [ ] 6. `eval/run_eval.py`: verifier pass rate, precision, recall, hallucinated quotes caught, calls and tokens, wall-clock time
- [ ] 7. AI Disclosure Statement from real logs: every model, provider, plan, limits with date checked, calls and tokens per run, and building tools including Claude Code
- [ ] 8. Run both outside testers unaided; rerun the timing with Probe on the same 5 transcripts
- [ ] 9. Time-Saved Report using only measured numbers
- [ ] 10. Human Judgment section and Responsible AI section
- [ ] 11. README polish: setup, demo mode, Ollama mode, honest limits
- [ ] 12. Devpost page in English with video, repo link and diagram; run the pre-submission checklist with Yash

### Dependencies
- Yash 2 unblocks everyone; Ishant 2 unblocks Ishant 4 and 5, Qeyam 4 and Yash 13.
- Ishant 5 must land before Ishant 6 can run.
