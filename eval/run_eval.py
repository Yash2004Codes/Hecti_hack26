"""Evaluation harness: run Probe on a labelled dataset and report honest metrics.

Usage: python -m eval.run_eval [--data data/sample] [--out eval/results] [--demo] [--local]
                               [--fresh] [--no-guide]

Results contain counts and ratios only: never prompts, transcript text or quotes.
"""

import argparse
import json
import re
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from rapidfuzz import fuzz

from probe.app.logic import agent_verdict, load_sample_dir
from probe.config import load_config
from probe.core.cache import Cache
from probe.core.guide_audit import audit
from probe.core.ingest import Transcript, Turn, is_interviewer, load_transcript
from probe.core.verify import normalize, verify_all
from probe.llm.client import AllProvidersFailed, LLMClient
from probe.pipeline import run_pipeline
from probe.schemas import Assumption, GuideFlag, Insight

QUOTE_MATCH = 80
GUIDE_MATCH = 85
INVENTED_SENTENCE = "We signed a three year contract worth nine hundred thousand euros last spring"
INVENTED_WORDS = "reportedly quarterly zeppelin"


def ratio(num: int, den: int) -> str:
    """Format a count ratio as 'n/d (0.77)'; no percentages. 'n/a' when den is 0."""
    return f"{num}/{den} ({num / den:.2f})" if den else f"{num}/{den} (n/a)"


# ------------------------------------------------------------------ insight metrics


def match_insights(pred: list[dict], gold: list[dict]) -> list[tuple[int, int]]:
    """One-to-one greedy match of predicted to gold insights, as (pred_idx, gold_idx).

    Same interview and same turn matches; otherwise the normalized quotes must have
    partial_ratio >= 80 with turn ids at most 1 apart. Manual-review items never match.
    """
    cands: list[tuple[float, int, int, int]] = []  # (-score, gap, pred, gold)
    for pi, p in enumerate(pred):
        if p.get("status") == "needs_manual_review":
            continue
        for gi, g in enumerate(gold):
            if p["interview_id"] != g["interview_id"]:
                continue
            gap = abs(p["turn_id"] - g["turn_id"])
            score = fuzz.partial_ratio(normalize(p["quote"]), normalize(g["quote"]))
            if gap == 0:
                cands.append((-(200 + score), gap, pi, gi))
            elif gap <= 1 and score >= QUOTE_MATCH:
                cands.append((-score, gap, pi, gi))
    cands.sort()
    used_p: set[int] = set()
    used_g: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, _, pi, gi in cands:
        if pi not in used_p and gi not in used_g:
            used_p.add(pi)
            used_g.add(gi)
            pairs.append((pi, gi))
    return sorted(pairs)


def insight_metrics(pred: list[dict], gold: list[dict]) -> dict:
    """Precision, recall and label accuracy on matched pairs."""
    pairs = match_insights(pred, gold)
    manual = sum(1 for p in pred if p.get("status") == "needs_manual_review")
    scored = len(pred) - manual
    ev = sum(pred[p]["evidence_type"] == gold[g]["evidence_type"] for p, g in pairs)
    st = sum(pred[p]["strength"] == gold[g]["strength"] for p, g in pairs)
    return {
        "predicted": scored,
        "manual_review": manual,
        "gold": len(gold),
        "matched": len(pairs),
        "precision": ratio(len(pairs), scored),
        "recall": ratio(len(pairs), len(gold)),
        "evidence_type_accuracy": ratio(ev, len(pairs)),
        "strength_accuracy": ratio(st, len(pairs)),
    }


def verifier_pass_rate(kept: list[Insight], dropped: int) -> dict:
    """Kept / (kept + dropped); manual-review items are excluded from kept."""
    n = sum(1 for i in kept if i.status == "ok")
    return {"kept": n, "dropped": dropped, "pass_rate": ratio(n, n + dropped)}


# ------------------------------------------------------------------ hallucination test


def _wrong_turn(turns: list[Turn], gold_turn: int, quote: str) -> int | None:
    """An interviewer turn (preferred) or another turn that does not contain the quote."""
    q = normalize(quote)
    others = [t for t in turns if t.turn_id != gold_turn and q not in normalize(t.text)]
    others.sort(key=lambda t: (not is_interviewer(t.speaker), abs(t.turn_id - gold_turn)))
    return others[0].turn_id if others else None


def _mutate_digits(text: str) -> str:
    return re.sub(r"\d", lambda m: str((int(m.group()) + 3) % 10), text)


def fabricated_variants(gold: list[dict], transcripts: dict[str, list[Turn]]) -> list[Insight]:
    """Build quotes that must be rejected: altered, invented, and real-but-misplaced."""
    out: list[Insight] = []

    def make(g: dict, n: str, quote: str, turn: int) -> None:
        out.append(
            Insight(
                id=f"fab-{len(out)}-{n}",
                interview_id=g["interview_id"],
                turn_id=turn,
                quote=quote,
                claim="fabricated",
                evidence_type="opinion",
                strength="weak",
            )
        )

    for g in gold:
        make(g, "alter", f"{_mutate_digits(g['quote'])} {INVENTED_WORDS}", g["turn_id"])
        make(g, "invent", INVENTED_SENTENCE, g["turn_id"])
        wrong = _wrong_turn(transcripts.get(g["interview_id"], []), g["turn_id"], g["quote"])
        if wrong is not None:
            make(g, "misplaced", g["quote"], wrong)
    return out


def hallucination_test(gold: list[dict], transcripts: dict[str, list[Turn]]) -> dict:
    """Deterministic, no LLM: the verifier must reject fakes and accept every real gold quote."""
    fakes = fabricated_variants(gold, transcripts)
    kept, _ = verify_all(fakes, transcripts)
    real = [
        Insight(
            id=f"real-{n}",
            interview_id=g["interview_id"],
            turn_id=g["turn_id"],
            quote=g["quote"],
            claim="real",
            evidence_type="opinion",
            strength="weak",
        )
        for n, g in enumerate(gold)
    ]
    real_kept, _ = verify_all(real, transcripts)
    return {
        "fabricated_total": len(fakes),
        "fabricated_caught": len(fakes) - len(kept),
        "caught": ratio(len(fakes) - len(kept), len(fakes)),
        "gold_quotes": len(real),
        "false_rejects": len(real) - len(real_kept),
    }


# ------------------------------------------------------------------ guide and assumptions


def guide_metrics(flags: list[GuideFlag], gold_bad: list[dict]) -> dict:
    """Recall of gold bad questions (fuzzy >= 85), type accuracy on matched, extra flags."""
    cands = []
    for fi, f in enumerate(flags):
        for gi, g in enumerate(gold_bad):
            s = fuzz.partial_ratio(normalize(f.question), normalize(g["question"]))
            if s >= GUIDE_MATCH:
                cands.append((s, fi, gi))
    cands.sort(reverse=True)
    uf: set[int] = set()
    ug: set[int] = set()
    pairs = []
    for _, fi, gi in cands:
        if fi not in uf and gi not in ug:
            uf.add(fi)
            ug.add(gi)
            pairs.append((fi, gi))
    typed = sum(flags[f].problem_type == gold_bad[g]["problem_type"] for f, g in pairs)
    return {
        "gold": len(gold_bad),
        "flags": len(flags),
        "matched": len(pairs),
        "recall": ratio(len(pairs), len(gold_bad)),
        "problem_type_accuracy": ratio(typed, len(pairs)),
        "extra_flags": len(flags) - len(pairs),
    }


def verdict_metrics(assumptions: list[Assumption], gold: list[dict]) -> dict:
    """Agreement between logic.agent_verdict and the gold verdict, by 1-based index."""
    by_idx = {g["index"]: g["verdict"] for g in gold}
    agree = sum(
        1 for n, a in enumerate(assumptions, 1) if n in by_idx and agent_verdict(a) == by_idx[n]
    )
    return {"total": len(by_idx), "agree": agree, "agreement": ratio(agree, len(by_idx))}


# ------------------------------------------------------------------ reporting


def to_markdown(r: dict) -> str:
    """Readable summary table of a results dict."""
    lines = [f"# Probe evaluation ({r['date']})", "", f"Status: **{r['status']}**"]
    if r.get("error"):
        lines.append(f"Error: `{r['error']}`")
    lines += ["", f"Dataset: {r['dataset']}", ""]
    rows: list[tuple[str, str]] = []
    if "insights" in r:
        i = r["insights"]
        rows += [
            ("Insight precision", i["precision"]),
            ("Insight recall", i["recall"]),
            ("Evidence type accuracy (matched)", i["evidence_type_accuracy"]),
            ("Strength accuracy (matched)", i["strength_accuracy"]),
            ("Manual-review insights", str(i["manual_review"])),
            ("Verifier pass rate", r["verifier"]["pass_rate"]),
            ("Fabricated quotes caught", r["hallucination"]["caught"]),
            ("Gold quotes wrongly rejected", str(r["hallucination"]["false_rejects"])),
            ("Assumption verdict agreement", r["verdicts"]["agreement"]),
        ]
    if "guide" in r:
        g = r["guide"]
        rows += [
            ("Guide bad-question recall", g["recall"]),
            ("Guide problem-type accuracy", g["problem_type_accuracy"]),
            ("Guide extra flags", str(g["extra_flags"])),
        ]
    s = r.get("stats", {})
    rows += [
        ("Model calls (cache hits)", f"{s.get('calls', 0)} ({s.get('cache_hits', 0)})"),
        ("Tokens in / out", f"{s.get('tokens_in', 0)} / {s.get('tokens_out', 0)}"),
        ("Fallbacks", str(s.get("fallbacks", 0))),
        ("Errors", str(len(s.get("errors", [])))),
        ("Time guide / pipeline / total (s)", " / ".join(f"{r['timing'][k]}" for k in TIMES)),
        ("Answered by", r.get("answered_by", "unknown")),
        ("Configured chain", " > ".join(r["providers"]) or "none"),
    ]
    lines += ["| Metric | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows]
    return "\n".join(lines) + "\n"


TIMES = ("guide_s", "pipeline_s", "total_s")


def write_results(results: dict, out_dir: Path, stamp: str) -> list[Path]:
    """Write eval_<stamp>.json, latest.json and latest.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    body = json.dumps(results, indent=2)
    paths = [out_dir / f"eval_{stamp}.json", out_dir / "latest.json"]
    for p in paths:
        p.write_text(body, encoding="utf-8")
    md = out_dir / "latest.md"
    md.write_text(to_markdown(results), encoding="utf-8")
    return paths + [md]


# ------------------------------------------------------------------ runner


def build_client(args: argparse.Namespace) -> LLMClient:
    """Create the client per the CLI flags (mirrors probe/cli.py)."""
    config = replace(load_config(), local_only=args.local, demo_mode=args.demo)
    use_memory = args.fresh or args.demo
    cache = Cache(":memory:" if use_memory else config.cache_path)
    if args.demo:
        cache.import_json(config.demo_cache_path)
    return LLMClient(config, cache=cache)


def answered_by(providers: list[str], stats: dict) -> str:
    """Which provider served the run. The client does not log the winner per call, so only
    claim one when nothing fell back or failed; otherwise say so instead of guessing."""
    if not stats.get("calls"):
        return "cache only (no model calls)"
    if providers and not stats.get("fallbacks") and not stats.get("errors"):
        return providers[0]
    return "mixed: see fallbacks and errors"


def load_gold(data: Path) -> dict:
    """Read gold.json from the dataset folder."""
    return json.loads((data / "gold.json").read_text(encoding="utf-8"))


def evaluate(
    client: LLMClient, transcripts: list[Transcript], guide: str, assumptions: list[str], gold: dict
) -> dict:
    """Run guide audit and pipeline, then compute every metric. May raise AllProvidersFailed."""
    t0 = time.perf_counter()
    flags = audit(guide, client) if guide.strip() else []
    t1 = time.perf_counter()
    result = run_pipeline(transcripts, [Assumption(text=a) for a in assumptions], client)
    t2 = time.perf_counter()
    turns = {t.interview_id: t.turns for t in transcripts}
    pred = [i.model_dump() for i in result.insights]
    out = {
        "insights": insight_metrics(pred, gold.get("insights", [])),
        "verifier": verifier_pass_rate(result.insights, result.dropped_count),
        "hallucination": hallucination_test(gold.get("insights", []), turns),
        "verdicts": verdict_metrics(result.synthesis.assumptions, gold.get("assumptions", [])),
        "stats": result.stats,
        "timing": {
            "guide_s": round(t1 - t0, 3),
            "pipeline_s": round(t2 - t1, 3),
            "total_s": round(t2 - t0, 3),
        },
    }
    if guide.strip():
        out["guide"] = guide_metrics(flags, gold.get("guide_bad_questions", []))
    return out


def main(argv: list[str] | None = None, client: LLMClient | None = None) -> int:
    """Run the evaluation and write results. Exit 1 if no model could answer."""
    ap = argparse.ArgumentParser(description="Probe evaluation harness")
    ap.add_argument("--data", default="data/sample")
    ap.add_argument("--out", default="eval/results")
    ap.add_argument("--demo", action="store_true", help="replay the committed demo cache")
    ap.add_argument("--local", action="store_true", help="Ollama only")
    ap.add_argument("--fresh", action="store_true", help="empty in-memory cache: real timing")
    ap.add_argument("--no-guide", action="store_true", help="skip the guide audit")
    args = ap.parse_args(argv)

    data = Path(args.data)
    sample = load_sample_dir(data)
    transcripts = [load_transcript(p) for p in sample["transcripts"]]
    client = client or build_client(args)
    guide = "" if args.no_guide else sample["guide"]
    now = datetime.now(UTC)
    results: dict = {
        "date": now.isoformat(timespec="seconds"),
        "status": "ok",
        "dataset": {
            "path": data.name,
            "interviews": len(transcripts),
            "turns": sum(len(t.turns) for t in transcripts),
            "assumptions": len(sample["assumptions"]),
        },
        "providers": [f"{p.name}:{p.model}" for p in client.providers],
        "mode": {"demo": args.demo, "local": args.local, "fresh": args.fresh},
    }
    results["dataset"] = (
        f"{results['dataset']['interviews']} interviews, {results['dataset']['turns']} turns, "
        f"{results['dataset']['assumptions']} assumptions"
    )
    code = 0
    try:
        results.update(evaluate(client, transcripts, guide, sample["assumptions"], load_gold(data)))
    except AllProvidersFailed as exc:
        code = 1
        results.update(
            status="needs_manual_review",
            error=type(exc).__name__,
            stats=client.stats.as_dict(),
            timing={k: 0.0 for k in TIMES},
        )
    results["answered_by"] = answered_by(results["providers"], results.get("stats", {}))
    write_results(results, Path(args.out), now.strftime("%Y%m%d-%H%M%S"))
    print(f"eval {results['status']}: results in {args.out}/latest.md")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
