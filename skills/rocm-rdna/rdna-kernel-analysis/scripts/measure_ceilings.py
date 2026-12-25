#!/usr/bin/env python3
"""Measure what this GPU can reach: memory bandwidth against working set, FP32 multiply-add, FP16/BF16 WMMA.

  python3 measure_ceilings.py [--out ceilings.json] [--mib 8,16,32,48,128,512]

Use the numbers as the roof of a Roofline plot instead of datasheet values. Needs torch and triton with
ROCm, and an otherwise idle GPU. Takes a minute or two.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import torch
import triton
import triton.language as tl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kernel_probe import other_gpu_processes  # noqa: E402


@triton.jit
def read_modify_write(x, BLOCK: tl.constexpr):
    p = x + tl.program_id(0) * BLOCK + tl.arange(0, BLOCK)
    tl.store(p, tl.load(p) + 1.0)


@triton.jit
def read_only(x, y, BLOCK: tl.constexpr):
    s = tl.sum(tl.load(x + tl.program_id(0) * BLOCK + tl.arange(0, BLOCK)))
    if s == 1.2345:  # keeps the loads alive
        tl.store(y, s)


@triton.jit
def fp32_fma(y, N, BLOCK: tl.constexpr):
    a = tl.arange(0, BLOCK).to(tl.float32) * 1e-6
    b, c, d = a + 0.1, a + 0.2, a + 0.3
    for _ in range(N):
        a = a * 0.999 + b
        b = b * 0.998 + c
        c = c * 0.997 + d
        d = d * 0.996 + a
        a = a * 0.999 + c
        b = b * 0.998 + d
        c = c * 0.997 + a
        d = d * 0.996 + b
    s = tl.sum(a + b + c + d)
    if s == 1.2345:
        tl.store(y, s)


@triton.jit
def wmma(y, N, M: tl.constexpr, K: tl.constexpr, BF16: tl.constexpr):
    a = tl.arange(0, M)[:, None] * 0.01 + tl.arange(0, K)[None, :] * 0.001
    b = tl.arange(0, K)[:, None] * 0.01 + tl.arange(0, 16)[None, :] * 0.001
    if BF16:
        a, b = a.to(tl.bfloat16), b.to(tl.bfloat16)
    else:
        a, b = a.to(tl.float16), b.to(tl.float16)
    acc = tl.zeros((M, 16), dtype=tl.float32)
    for _ in range(N):
        acc = tl.dot(a, b, acc=acc)
    s = tl.sum(tl.sum(acc, 1), 0)
    if s == 1.2345:
        tl.store(y, s)


def timed_ms(fn, calls: int) -> float:
    for _ in range(3):
        fn()
    times = []
    for _ in range(7):
        start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        start.record()
        for _ in range(calls):
            fn()
        end.record()
        torch.cuda.synchronize()
        times.append(start.elapsed_time(end) / calls)
    return statistics.median(times)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--mib", default="8,16,24,32,40,48,128,512", help="working sets for the bandwidth sweep")
    args = ap.parse_args()
    props = torch.cuda.get_device_properties(0)
    result: dict = {"gpu": props.name, "arch": getattr(props, "gcnArchName", ""), "torch": torch.__version__,
                    "bandwidth_gb_s": [], "tflops": {}}
    print(result["gpu"], result["arch"])
    y = torch.zeros(1, device="cuda")

    for mib in (int(m) for m in args.mib.split(",")):
        n = mib * 2**20 // 4
        x = torch.zeros(n, device="cuda")
        row = {"mib": mib, "read_modify_write": 0.0, "read": 0.0}
        for block, warps in ((256, 2), (512, 2), (512, 4), (1024, 4), (2048, 4)):
            calls = max(10, 4096 // mib)
            t = timed_ms(lambda: read_modify_write[(n // block,)](x, block, num_warps=warps), calls)
            row["read_modify_write"] = max(row["read_modify_write"], round(2 * n * 4 / t / 1e6, 1))
            t = timed_ms(lambda: read_only[(n // block,)](x, y, block, num_warps=warps), calls)
            row["read"] = max(row["read"], round(n * 4 / t / 1e6, 1))
        result["bandwidth_gb_s"].append(row)
        print(row, flush=True)
        del x
        torch.cuda.empty_cache()

    best = 0.0
    for block, warps, grid in ((256, 1, 5120), (256, 2, 5120), (512, 4, 2560)):
        t = timed_ms(lambda: fp32_fma[(grid,)](y, 4000, block, num_warps=warps), 3)
        best = max(best, grid * block * 4000 * 8 * 2 / t / 1e9)
    result["tflops"]["fp32_fma"] = round(best, 2)
    for bf16 in (False, True):
        best = 0.0
        for m, k, warps in ((16, 16, 1), (16, 32, 1), (32, 32, 2), (16, 64, 2)):
            t = timed_ms(lambda: wmma[(1280,)](y, 20000, m, k, bf16, num_warps=warps), 1)
            best = max(best, 2 * m * k * 16 * 20000 * 1280 / t / 1e9)
        result["tflops"]["bf16_wmma" if bf16 else "fp16_wmma"] = round(best, 2)
    print(result["tflops"])
    if other_gpu_processes():
        print("WARNING: another process is using the GPU, repeat the measurement")
    if args.out:
        args.out.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
