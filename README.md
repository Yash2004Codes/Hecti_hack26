# Probe

Probe is a customer-discovery auditor for early-stage founders.

- Probe audits your interview guide.
- Probe extracts insights. Each insight has a verbatim quote. Plain Python checks the quote.
- Probe asks you to write your own reading before it shows its reading (blind-first).
- Probe exports only the insights that you validated.

The agent proposes. The founder decides which insights are true and which assumptions survive.

## Quick start (demo mode, no key)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
DEMO_MODE=true streamlit run probe/app/streamlit_app.py
```

Or run `docker compose up` and open http://localhost:8501. Demo mode is the default there. The Docker build is not yet confirmed.

## Run with your own free keys

1. Copy the file: `cp .env.example .env`.
2. Set `GROQ_API_KEY` or `GEMINI_API_KEY` in `.env`. Both providers have a free tier.
3. Set `GEMINI_MODEL` in `.env`. The code default `gemini-2.0-flash` returned HTTP 404 for our
   key on 2026-12-04. We recommend `gemini-3.5-flash-lite`.
   The model `gemini-3.5-flash` works, but its free tier has 20 requests per day.
4. Run `python scripts/check_providers.py`. It sends one JSON call to each provider.
5. Run the CLI:
   `python -m probe.cli -t data/sample/p1.txt -a "Students pay for X" --guide data/sample/guide.md`

Do not commit the `.env` file. It contains your API keys.

## Demo mode

Demo mode replays saved answers from `data/sample/demo_cache.json`. It makes 0 model calls.
It works only with the bundled synthetic data. Set `DEMO_MODE=true` to use it.

## Offline and private mode (Ollama)

1. Install [Ollama](https://ollama.com).
2. Run `ollama pull qwen2.5:7b`.
3. Use `--local` in the CLI, or the local-only option in the app.

No data leaves your laptop in this mode. We did not test Ollama in the measured runs.

## How it works

Probe parses transcripts into numbered turns. It redacts emails and phone numbers before any
model call. The model proposes insights. `core/verify.py` keeps an insight only if its quote is
in the cited interviewee turn (normalized match or fuzzy score of 90 or more).
Probe drops unverified insights and counts them.

Probe tries the providers in order (Groq, Gemini, Ollama) with backoff and one JSON repair
retry. If all calls fail, Probe marks the item `needs_manual_review`. A SQLite cache stores the
replies.

## Honest limits

- With fewer than 5 interviews, Probe shows a "too few to generalize" banner. It shows no percentages.
- Probe rejects quotes under 3 words.
- Speaker detection needs `Name:` prefixes. Probe splits unlabeled text by paragraph.
- Redaction covers emails and phone numbers only. It does not cover names or addresses.
  Use synthetic or consented transcripts.
- The fuzzy rule can pass a long real quote with invented words added (9 of 129 fabricated quotes).
- Free-tier limits and model names change. Check them before you rely on a provider.
- Groq and Ollama are not tested. The manual baseline and outside testers are Not measured yet.

## Evaluation

The latest run is on 2026-12-04. It used the Gemini free tier, `gemini-3.5-flash-lite`, and an
empty cache. The data is 6 synthetic interviews with 208 turns. Of the 6 interviews, 4 were fully analysed. On p1 and p2 Gemini returned HTTP 500, and Probe marked them for manual review. The total time includes the failed calls.

| Metric | Value |
|---|---|
| Insight precision | 18/23 |
| Insight recall | 18/43 |
| Verifier pass rate | 23/23 |
| Fabricated quotes caught | 120/129 |
| Gold quotes wrongly rejected | 0 |
| Guide bad-question recall | 4/4 |
| Model calls | 20 |
| Total time | 85.0 s (6 uploaded, 4 fully analysed, 2 failed) |

Gemini returned HTTP 500 on 2 chunks. Probe marked them `needs_manual_review`.
See [eval/results/latest.md](eval/results/latest.md) for all metrics.
Run `python -m eval.run_eval --fresh` to repeat the eval. Add `--demo` to replay the saved answers.

## Docs

- [AI disclosure](docs/ai_disclosure.md)
- [Time-saved report](docs/time_saved_report.md)
- [Responsible AI](docs/responsible_ai.md)
- [Human judgment](docs/human_judgment.md)
- [Devpost draft](docs/devpost.md)
- [Wireframes](docs/wireframes.md)
- [Architecture diagram](docs/architecture.png) (source: `docs/architecture.dot`)
- [Baseline timing protocol](docs/testing/baseline_timing.md)
- [Tester task](docs/testing/tester_task.md)
- [Demo video](docs/demo/probe_demo.mp4) (87 s) and [screens](docs/demo/screens/)
- [Sample data](data/sample/README.md)

## Project structure

- `probe/schemas.py`, `probe/config.py`: shared types and settings.
- `probe/llm/client.py`: provider chain.
- `probe/core/`: ingest, guide audit, extract, verify, synthesize, cache.
- `probe/pipeline.py`, `probe/cli.py`: orchestration and command line.
- `probe/app/streamlit_app.py`: the app.
- `data/sample/`: synthetic interviews, guide, assumptions, gold answers, demo cache.
- `eval/run_eval.py`, `eval/results/`: the eval script and its results.
- `scripts/`: `check_providers.py` and `record_demo.py`.
- `tests/`: pytest suite.
- `docs/`: reports, disclosure, demo video.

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
- [x] 1. Wireframe the 6 screens: setup, guide audit, upload, blind-first, review, report
- [x] 2. Streamlit shell with stepper and session state, calling the real core
- [x] 3. Guide-audit screen: original beside rewrite, accept, edit, reject
- [x] 4. Upload screen with a "load sample data" button
- [x] 5. Blind-first screen: takeaways and marks lock before Reveal works
- [x] 6. Review screen: insight cards (claim, quote with turn id, evidence badge, strength, verified tick), accept, reject, edit, override reason, progress counter
- [x] 7. "Bulk dismiss weak evidence": compliment and hypothetical insights only, with a count and confirm, recorded as `rejected` with reason "bulk: compliment/hypothetical", counted separately in the report
- [x] 8. Disable export until every insight is resolved
- [x] 9. Report page: validated insights, coverage matrix, agreement summary, sample-size banner, calls counter, Markdown and PDF export
- [x] 10. Error states: rate limit, model offline, empty transcript, N unverifiable insights dropped; `needs_manual_review` items can only be rejected
- [ ] 11. Sit with the outside testers, watch silently, note every confusing moment, then polish
- [x] 12. Export the architecture diagram as a clean PNG
- [ ] 13. Record the 3-minute demo and upload it; check it plays logged out

### Ishant: data, evaluation, documents
- [ ] 1. Recruit 2 outside testers (not on the team) and write their exact task
- [x] 2. 6 synthetic transcripts for one fictional product with planted traps (leading questions, compliments, hypotheticals, one clear past behavior with a number, one contradiction). Synthetic or consented only, never real people's data
- [x] 3. Interview guide with 4 deliberately bad questions, plus `assumptions.json`
- [ ] 4. Time the manual baseline with a stopwatch on 5 transcripts, no AI (needs task 2)
- [x] 5. Gold answers: correct insights, evidence types, assumption verdicts (`gold.json`)
- [x] 6. `eval/run_eval.py`: verifier pass rate, precision, recall, hallucinated quotes caught, calls and tokens, wall-clock time
- [x] 7. AI Disclosure Statement from real logs: every model, provider, plan, limits with date checked, calls and tokens per run, and building tools including Claude Code
- [ ] 8. Run both outside testers unaided; rerun the timing with Probe on the same 5 transcripts
- [ ] 9. Time-Saved Report using only measured numbers
- [x] 10. Human Judgment section and Responsible AI section
- [x] 11. README polish: setup, demo mode, Ollama mode, honest limits
- [ ] 12. Devpost page in English with video, repo link and diagram; run the pre-submission checklist with Yash

### Dependencies
- Yash 2 unblocks everyone; Ishant 2 unblocks Ishant 4 and 5, Qeyam 4 and Yash 13.
- Ishant 5 must land before Ishant 6 can run.
