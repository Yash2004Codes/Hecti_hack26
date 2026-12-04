# Project: Probe, a customer-discovery auditor agent
HETIC "AI Agents for Founders Challenge". Deadline Dec 18 2026, 5 PM Paris (submit Dec 16).

## What it does
Founder pastes an interview guide and uploads transcripts. Probe (1) audits the guide for leading/hypothetical questions, (2) extracts insights each backed by a VERBATIM quote a Python verifier confirms, (3) makes the founder commit to their own reading BEFORE seeing the agent's (blind-first), (4) lists assumptions with no evidence, (5) exports only founder-validated insights.

## Non-negotiable rules
1. FREE AT RUNTIME ONLY: Groq free tier, Google AI Studio free tier, Ollama. No paid provider or dependency.
2. NO SECRETS: env vars via .env only; .env.example has empty values; never log prompts containing transcripts.
3. HUMAN IN CHARGE: never auto-approve; export blocked until every insight has a decision; overrides need a one-line reason.
4. NEVER GUESS: failed call / invalid JSON after one repair retry => status="needs_manual_review". Never fabricate quotes.
5. SHOW EVIDENCE: every insight has quote + interview_id + turn_id; drop unverified and report the count.
6. FRUGAL: SQLite cache keyed by sha256; temperature 0; count calls/tokens per run.
7. PRIVACY: redact emails/phones before any cloud call; local-only Ollama mode; synthetic sample data.
8. HONEST LIMITS: <5 interviews => "too few to generalize" banner, no percentages.

## Stack and style
Python 3.11, Streamlit, Pydantic v2, openai SDK (generic, base_url per provider), rapidfuzz, pytest. Type hints, small pure functions, docstrings on public functions, black + ruff (line length 100). Every module gets tests in tests/.

## Layout
probe/schemas.py, config.py, pipeline.py, cli.py, llm/{client,prompts}.py, core/{ingest,guide_audit,extract,verify,synthesize,cache}.py, app/streamlit_app.py, data/sample/, eval/run_eval.py, scripts/, tests/, docs/.

## Schemas: do not change field names without asking (see probe/schemas.py).

## Review UX note
Bulk-dismiss in the review screen applies only to compliment/hypothetical insights, needs a confirm, records decision="rejected" with override_reason "bulk: compliment/hypothetical", and never bypasses the export gate.
