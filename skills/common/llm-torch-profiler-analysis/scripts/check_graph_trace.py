#!/usr/bin/env python3
"""Check that a trace taken with HIP/CUDA Graph on kept the kernels of every graph replay.

  python3 check_graph_trace.py trace.json.gz [more ...] [--min 0.9]

A trace may replay several graphs of different size (draft and verify, prefill and decode). A size counts as
a real graph when at least 10% of the replays show it; replays that match no such size lost kernels.
Exits with 1 when fewer than --min of the replays are complete, or when a trace has no kernels at all.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import sys
from pathlib import Path


def replay_sizes(events: list[dict]) -> tuple[list[int], int]:
    """Kernels per graph launch, and the total number of kernel events."""
    kernels = collections.Counter(e.get("args", {}).get("correlation") for e in events if e.get("cat") == "kernel")
    launches = [e["args"]["correlation"] for e in events
                if e.get("name") in ("hipGraphLaunch", "cudaGraphLaunch") and "correlation" in e.get("args", {})]
    return [kernels[c] for c in launches], sum(kernels.values())


def complete_replays(sizes: list[int]) -> int:
    seen = collections.Counter(sizes)
    graphs = [s for s, n in seen.items() if s and n >= max(2, 0.1 * len(sizes))]
    return sum(any(abs(s - g) <= 0.02 * g for g in graphs) for s in sizes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("traces", nargs="+", type=Path)
    ap.add_argument("--min", type=float, default=0.9)
    args = ap.parse_args(argv)
    bad = False
    for path in args.traces:
        with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
        sizes, total = replay_sizes(data["traceEvents"] if isinstance(data, dict) else data)
        if not sizes:
            bad |= not total
            print(f"{'ok  ' if total else 'FAIL'} {path.name}: no graph replay, {total} kernels")
            continue
        full = complete_replays(sizes)
        ok = full >= args.min * len(sizes)
        bad |= not ok
        common = ", ".join(f"{s} kernels x{n}" for s, n in collections.Counter(sizes).most_common(4))
        print(f"{'ok  ' if ok else 'FAIL'} {path.name}: {full}/{len(sizes)} replays complete ({common})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
