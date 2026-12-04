"""Command-line runner: one or more transcripts end to end.

Example: python -m probe.cli -t data/sample/p1.txt -a "Students pay for X" --guide guide.md
"""

import argparse
import json
from dataclasses import replace

from probe.config import load_config
from probe.core.cache import Cache
from probe.core.guide_audit import audit
from probe.core.ingest import load_transcript
from probe.llm.client import AllProvidersFailed, LLMClient
from probe.pipeline import run_pipeline
from probe.schemas import Assumption


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline and print a JSON report. Returns a process exit code."""
    ap = argparse.ArgumentParser(description="Probe: customer-discovery auditor")
    ap.add_argument("-t", "--transcripts", nargs="+", required=True, help="txt/md/vtt files")
    ap.add_argument("-a", "--assumption", action="append", default=[], help="repeatable")
    ap.add_argument("--guide", help="interview guide file to audit")
    ap.add_argument("--local", action="store_true", help="Ollama only, nothing leaves the laptop")
    ap.add_argument("--demo", action="store_true", help="replay the committed demo cache")
    ap.add_argument("--export-cache", help="write the cache to this JSON file after the run")
    args = ap.parse_args(argv)

    config = replace(load_config(), local_only=args.local, demo_mode=args.demo)
    cache = Cache(":memory:" if args.demo else config.cache_path)
    if args.demo:
        cache.import_json(config.demo_cache_path)
    client = LLMClient(config, cache=cache)
    try:
        flags = []
        if args.guide:
            with open(args.guide, encoding="utf-8") as fh:
                flags = audit(fh.read(), client)
        result = run_pipeline(
            [load_transcript(p) for p in args.transcripts],
            [Assumption(text=a) for a in args.assumption],
            client,
        )
    except AllProvidersFailed as exc:
        print(f"No model available: {exc}")
        return 1
    print(
        json.dumps(
            {
                "guide_flags": [f.model_dump() for f in flags],
                "insights": [i.model_dump() for i in result.insights],
                "dropped_unverified": result.dropped_count,
                "synthesis": result.synthesis.model_dump(),
                "stats": client.stats.as_dict(),
            },
            indent=2,
        )
    )
    if args.export_cache:
        cache.export_json(args.export_cache)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
