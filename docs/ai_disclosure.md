# AI disclosure

This file lists each AI model, provider and tool that Probe uses or that the team used.
Date checked: 2026-12-04. All numbers come from `eval/results/latest.md`.

## Models at runtime

Probe uses only free tiers at runtime. It has no paid provider.

| Provider | Plan | Status in measured runs |
|----------|------|-------------------------|
| Google AI Studio (Gemini) | Free tier | Used. Model `gemini-3.5-flash-lite` |
| Groq | Free tier | Supported. Not tested (no key) |
| Ollama (local) | Local, no cost | Supported. Not tested (not installed) |

## Limits checked on 2026-12-04

- Gemini free tier is confirmed for the key. Google returned HTTP 429 on `gemini-3.5-flash`.
  The quota name was `GenerateRequestsPerDayPerProjectPerModel-FreeTier`. The limit was 20.
  This is 20 requests per day for each model.
- `gemini-2.0-flash` (the code default) returned HTTP 404 for this key.
- `gemini-2.5-flash` returned HTTP 404 for this key.
- Set `GEMINI_MODEL` in `.env`. The recommended value is `gemini-3.5-flash-lite`.
  The model `gemini-3.5-flash` works, but it has 20 requests per day.
- Groq limits: Not measured. Ollama limits: Not measured.
- Free-tier limits and model names change. Check them again before you rely on a provider.

## Calls and tokens for one run

The eval run used `gemini-3.5-flash-lite` with an empty cache. The data is 6 synthetic
interviews with 208 turns and 4 assumptions.

| Measure | Value |
|---------|-------|
| Model calls | 20 |
| Cache hits | 0 |
| Tokens in (approximate) | 23,340 |
| Tokens out (approximate) | 2,342 |
| Fallbacks | 2 |
| Errors | 4 |
| Wall time: guide audit | 4.7 s |
| Wall time: pipeline | 80.3 s |
| Wall time: total | 85.0 s (6 uploaded, 4 fully analysed, 2 failed) |

- Probe estimates tokens with the rule 4 characters = 1 token. The provider count can differ.
- Gemini returned HTTP 500 on 2 chunks. Probe marked those 2 items `needs_manual_review`.
  Probe did not guess.
- The demo cache `data/sample/demo_cache.json` comes from this run. A replay makes 0 calls and
  gives identical metrics.

## Building tools

| Tool | What it did |
|------|-------------|
| Claude Code (Anthropic) with Claude Opus 5.5 | Main coding work and critical reviews |
| Claude Code with Claude Sonnet 5.5 (subagents) | Sample data, eval script, docs |
| Claude Code plugins: frontend-design, pyright-lsp, security-guidance | UI design help, type checks, security checks |
| Playwright (Chromium) and ffmpeg | Record the demo video `docs/demo/probe_demo.mp4` |
| Graphviz | Draw the architecture diagram `docs/architecture.png` |

## What the team did by hand

- The team set the product rules in `CLAUDE.md`.
- Claude Code wrote most of the code and docs on the branches `qayam-shaikh` and `ishant`.
- A team member must review the pull request before the merge into `main`.
- The team set the scope and the schemas. The founder of each task accepts or rejects the AI work.
- The manual baseline timing and the outside tester sessions are Not measured yet.
  They need people. The protocols are in `docs/testing/`.

## Data

- All interview data is synthetic. It has no real person. It is in `data/sample/`.
- Probe redacts emails and phone numbers before any cloud call. It does not redact names.
- Local-only mode with Ollama sends no data outside the laptop.
- Probe does not log prompts or transcripts.
