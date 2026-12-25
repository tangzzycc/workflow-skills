#!/usr/bin/env python3
"""Compare one step of inference with the shortest time the hardware allows.

  python3 perf_budget.py budget.json

budget.json describes one step (one decode step, one prefill, one denoising step, one kernel call):
{
  "bandwidth_gb_s": 244, "tflops": 54.8,       measured ceilings, not datasheet values
  "step_ms": 26.5,                             measured step time, optional
  "segments": [
    {"name": "lm_head", "gb": 1.34, "gflop": 2.7, "ms": 5.84, "kernels": 1},
    {"name": "LoRA",    "gb": 0.15, "gflop": 0.15, "ms": 5.06, "kernels": 759}
  ]
}
"gb" is what the segment reads and writes. "ms" is the measured kernel time and may be left out before
profiling. A segment may set its own "tflops" when it uses a different data type.

The table is sorted by the time that could be saved at most, which is where to look first.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def analyse(budget: dict) -> dict:
    bandwidth = budget["bandwidth_gb_s"]
    rows = []
    for seg in budget["segments"]:
        flops_limit = seg.get("tflops", budget["tflops"])
        gb, gflop = seg.get("gb", 0.0), seg.get("gflop", 0.0)
        by_memory, by_compute = gb / bandwidth * 1e3, gflop / flops_limit
        row = {"name": seg["name"], "gb": gb, "gflop": gflop, "kernels": seg.get("kernels"), "ms": seg.get("ms"),
               "floor_ms": max(by_memory, by_compute), "bound": "带宽" if by_memory >= by_compute else "算力"}
        if row["ms"]:
            row["mbu"], row["mfu"] = by_memory / row["ms"], by_compute / row["ms"]
            row["excess_ms"] = row["ms"] - row["floor_ms"]
        rows.append(row)
    rows.sort(key=lambda r: -r.get("excess_ms", r["floor_ms"]))
    floor = sum(r["floor_ms"] for r in rows)
    measured = [r["ms"] for r in rows if r["ms"]]
    out = {"rows": rows, "floor_ms": floor, "kernel_ms": sum(measured) if len(measured) == len(rows) else None}
    step = budget.get("step_ms")
    if step:
        out["step_ms"] = step
        out["mbu"] = sum(r["gb"] for r in rows) / bandwidth * 1e3 / step
        if out["kernel_ms"] is not None:
            out["other_ms"] = step - out["kernel_ms"]
    return out


def render(result: dict) -> str:
    step = result.get("step_ms")
    fmt = lambda v, spec: "" if v is None else format(v, spec)
    lines = ["| 部分 | 读写 GB | GFLOP | 受限于 | 最短 ms | 实测 ms | 内核数 | MBU | MFU | 最多可省 ms | 占整步 |",
             "| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in result["rows"]:
        excess = r.get("excess_ms")
        share = excess / step if step and excess is not None else None
        lines.append(f"| {r['name']} | {r['gb']:.3g} | {r['gflop']:.3g} | {r['bound']} | {r['floor_ms']:.2f} | {fmt(r['ms'], '.2f')} | "
                     f"{fmt(r['kernels'], 'd')} | {fmt(r.get('mbu'), '.0%')} | {fmt(r.get('mfu'), '.1%')} | {fmt(excess, '.2f')} | {fmt(share, '.0%')} |")
    lines += ["", f"最短耗时合计 {result['floor_ms']:.2f} ms"]
    if step:
        lines[-1] += f"，实测单步 {step:.2f} ms，整步 MBU {result['mbu']:.0%}，理论上最多快 {step / result['floor_ms']:.2f} 倍"
        other = result.get("other_ms")
        if other is not None:
            lines.append(f"没有归到任何一段的时间 {other:.2f} ms（内核间隙、CPU 发射、未列出的内核），占 {other / step:.0%}")
            if other < -0.02 * step:
                lines.append("各段之和超过了单步：有内核并行执行，或者两组数据不是同一次测量")
    for r in result["rows"]:
        if max(r.get("mbu", 0), r.get("mfu", 0)) > 1.02:
            lines.append(f"{r['name']} 的利用率超过 100%：检查字节数、上限，或数据是否留在了缓存里")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("budget", type=Path)
    args = ap.parse_args(argv)
    print(render(analyse(json.loads(args.budget.read_text(encoding="utf-8")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
