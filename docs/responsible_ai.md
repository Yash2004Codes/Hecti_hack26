# Responsible AI notes

This file describes how Probe protects privacy, stays honest, and limits cost.
It also lists known limits and misuse risks.

## Privacy

- Probe redacts emails and phone numbers before any model call. The code is `redact_text` and
  `parse_transcript` in `probe/core/ingest.py`.
- Probe does not redact names or addresses. Use only synthetic or consented transcripts.
- Local-only mode uses Ollama on the founder laptop. No data leaves the machine.
  Use `--local` in the CLI or the "Local only" option in the app.
- Probe does not log prompts or transcripts. Do not add such logs.
- The sample data in `data/sample/` is synthetic. It has no real person.
- Keys live in `.env` only. Do not commit `.env`. `.env.example` has empty values.

## Honesty

- A plain Python check verifies each quote (`verify` in `probe/core/verify.py`). The model does
  not judge its own quote.
- The check looks only at the cited interviewee turn. It uses a normalized match or a rapidfuzz
  score of 90 or more. It rejects quotes under 3 words.
- Probe drops each unverified insight. It reports the dropped count on the review screen.
- Probe never guesses. If a call fails or the JSON is invalid after one repair retry, the item
  gets `status="needs_manual_review"`. Probe makes no quote for it.
- With fewer than 5 interviews, Probe shows the banner "too few to generalize"
  (`sample_size_banner` in `probe/core/synthesize.py`).
- Probe never shows percentages.
- Every insight shows its quote, interview id and turn id.

## Frugality

- Probe uses only free tiers at runtime: Groq, Google AI Studio and Ollama. It has no paid
  provider and no paid dependency.
- Every call uses temperature 0 (`openai_chat` in `probe/llm/client.py`).
- A SQLite cache stores replies by sha256 key (`probe/core/cache.py`). A repeat call costs
  nothing.
- A counter records calls, cache hits and tokens for each run (`as_dict` in
  `probe/llm/client.py`). The report shows the counts.
- Token counts are an estimate from `approx_tokens`. The real provider count can differ.

## Known limits and failure modes

- Speaker detection needs `Name:` prefixes. Unlabeled text is split by paragraph, and the
  speaker can be wrong.
- Redaction misses names, addresses and other personal data.
- Free-tier limits and model names change. Check them before you rely on a provider.
- If all providers fail, many insights can be `needs_manual_review`. The founder must read them.
- A verified quote proves only that the words exist in the turn. It does not prove the claim
  is correct or that the model read the context well.
- The fuzzy match can accept a quote with small word changes.
- Demo mode replays saved answers. It works only for the bundled sample data.
- Results from few interviews do not show what all customers think.

## Misuse risks and mitigations

| Risk | Mitigation |
|------|------------|
| The founder treats leads as conclusions | The banner for few interviews, no percentages, and the founder must decide each insight |
| The founder accepts all insights without thought | Blind-first lock first, then one-line reasons for overrides, then the export gate |
| The founder uploads data without consent | Tell the founder to get consent first. Use local-only mode for private data |
| The founder trusts the agent over the evidence | Each insight shows the quote, interview id and turn id for a check |
| Personal data goes to a cloud provider | Email and phone redaction, local-only mode, and a warning about names |
| A leading guide creates biased answers | The guide audit flags leading and hypothetical questions |

## Interviewee consent

Before the founder records an interview, the founder tells the interviewee how the data is
used. The founder keeps the consent record. Probe does not store consent.
