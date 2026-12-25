#!/usr/bin/env python3
"""Run variants of a benchmark in alternating order and report what each change is worth.

  python3 ablation.py plan.json --out runs.jsonl        # run, then print the table
  python3 ablation.py plan.json --out runs.jsonl --report   # only print the table again

plan.json:
{
  "metric": "total_ms", "higher_is_better": false,
  "control": "plain_ms",                    optional: a metric the changes should not move
  "rounds": 3, "timeout_s": 1800,
  "variants": [
    {"name": "基线",   "cmd": "./bench.sh", "env": {"FAST_A": "0", "FAST_B": "0"}},
    {"name": "+ A",    "cmd": "./bench.sh", "env": {"FAST_A": "1", "FAST_B": "0"}},
    {"name": "+ A + B","cmd": "./bench.sh", "env": {"FAST_A": "1", "FAST_B": "1"}}
  ]
}
Each command starts whatever it needs, cleans up after itself, and prints its metrics as one JSON object
on the last line of stdout. A variant is compared with the one before it; set "versus" to another name for
leave-one-out runs. Every second round runs in reverse order, so slow drift does not favour one variant.

A change counts as real only when the runs of both variants do not overlap. Results are appended to --out;
rerun with the same file to add rounds.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

DRIFT = 0.02


def last_json(text: str) -> dict:
    for line in reversed(text.strip().splitlines()):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("no JSON object in the output")


def run(plan: dict, out: Path) -> int:
    done = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    first = max((r["round"] for r in done), default=-1) + 1
    failures = 0
    for i in range(first, first + plan.get("rounds", 3)):
        order = plan["variants"] if i % 2 == 0 else plan["variants"][::-1]
        for v in order:
            record = {"round": i, "name": v["name"]}
            try:
                env = {**os.environ, **{k: str(x) for k, x in v.get("env", {}).items()}}
                p = subprocess.run(v["cmd"], shell=True, env=env, capture_output=True, text=True, timeout=plan.get("timeout_s", 1800))
                if p.returncode:
                    raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()[-300:]}")
                record["metrics"] = last_json(p.stdout)
                float(record["metrics"][plan["metric"]])
            except (RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
                record = {"round": i, "name": v["name"], "error": f"{type(exc).__name__}: {exc}"}
                failures += 1
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"round {i} {v['name']}: {record.get('error') or record['metrics'][plan['metric']]}", file=sys.stderr, flush=True)
    return failures


def report(plan: dict, records: list[dict]) -> str:
    metric, control = plan["metric"], plan.get("control")
    sign = 1 if plan.get("higher_is_better") else -1
    ok = [r for r in records if "metrics" in r]
    notes = [f"失败：第 {r['round'] + 1} 轮 {r['name']}，{r['error']}" for r in records if "error" in r]
    if control:
        seen = [r for r in ok if control in r["metrics"]]
        if seen:
            middle = statistics.median(r["metrics"][control] for r in seen)
            for r in seen:
                off = r["metrics"][control] / middle - 1
                if abs(off) > DRIFT:
                    notes.append(f"对照漂移：第 {r['round'] + 1} 轮 {r['name']} 的 {control} 偏离中位数 {off:+.1%}，这次结果不可信")
    values = {v["name"]: [r["metrics"][metric] for r in ok if r["name"] == v["name"]] for v in plan["variants"]}
    lines = [f"| 配置 | {metric} 中位数 | 范围 | 轮数 | 对比对象 | 变化 | 相对首行 | 判断 |", "| --- | ---: | ---: | ---: | --- | ---: | ---: | --- |"]
    base = values[plan["variants"][0]["name"]]
    previous = None
    for v in plan["variants"]:
        mine = values[v["name"]]
        versus = v.get("versus", previous)
        previous = v["name"]
        if not mine:
            lines.append(f"| {v['name']} | | | 0 | | | | 没有数据 |")
            continue
        mid = statistics.median(mine)
        change = total = verdict = ""
        if versus and values.get(versus):
            other = values[versus]
            delta = mid / statistics.median(other) - 1
            change = f"{delta:+.1%}"
            if min(len(mine), len(other)) < 2:
                verdict = "轮数不够"
            elif max(min(mine), min(other)) <= min(max(mine), max(other)):
                verdict = "在波动范围内"
            else:
                verdict = "变好" if delta * sign > 0 else "变差"
        if base and v is not plan["variants"][0]:
            total = f"{mid / statistics.median(base) - 1:+.1%}"
        lines.append(f"| {v['name']} | {mid:.4g} | {min(mine):.4g}–{max(mine):.4g} | {len(mine)} | {versus or ''} | {change} | {total} | {verdict} |")
    return "\n".join(lines + ([""] + notes if notes else []))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    names = [v["name"] for v in plan["variants"]]
    if len(set(names)) != len(names):
        sys.exit("variant names must be unique")
    for v in plan["variants"]:
        if v.get("versus", names[0]) not in names:
            sys.exit(f"{v['name']}: unknown variant in versus: {v['versus']}")
    failures = 0 if args.report else run(plan, args.out)
    print(report(plan, [json.loads(x) for x in args.out.read_text(encoding="utf-8").splitlines()]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
