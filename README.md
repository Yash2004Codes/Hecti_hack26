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
