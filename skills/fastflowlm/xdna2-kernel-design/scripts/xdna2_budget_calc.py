#!/usr/bin/env python3
"""Deterministic resource, Roofline, and TOPS calculator for AMD XDNA 2 (AIE2P) kernels.

Standard library only (Python 3.11+). No hardcoded personal paths or model names.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

L1_USABLE_BYTES = 63 * 1024        # 64 KiB minus ~1 KiB stack/RTP
L1_TOTAL_BYTES = 64 * 1024
L1_BANK_BYTES = 16 * 1024
MEMTILE_BYTES = 512 * 1024         # 512 KiB per MemTile column
DMA_BYTES_PER_CLK = {"xdna2": 8.0, "xdna1": 4.0}  # one stream channel, one direction

# Exact bytes per element (supports block-floating-point & packed sub-byte formats)
DTYPE_BYTES_MAP: dict[str, float] = {
    "int4": 0.5,
    "uint4": 0.5,
    "q4_1": 0.625,       # 32-elem block: 16B nibbles + 2B scale + 2B min = 20B / 32 = 0.625 B/elem
    "int8": 1.0,
    "uint8": 1.0,
    "bfp16": 1.125,      # bfp16ebs8: 8 mantissas + 1 shared exp = 9B / 8 = 1.125 B/elem
    "bfp16ebs8": 1.125,
    "bfp16ebs16": 1.0625,  # 16 mantissas + 1 shared exp = 17B / 16 = 1.0625 B/elem
    "bf16": 2.0,
    "bfloat16": 2.0,
    "fp16": 2.0,
    "int16": 2.0,
    "uint16": 2.0,
    "fp32": 4.0,
    "int32": 4.0,
}

# Exact npu4_dpm_clk_table (DPM 0..7: (dpm_level, npuclk_mhz, hclk_mhz)) from amdxdna npu4_regs.c
NPU4_DPM_CLK_TABLE: list[tuple[int, int, int]] = [
    (0, 396, 792),
    (1, 600, 1056),
    (2, 792, 1152),
    (3, 975, 1267),
    (4, 975, 1267),
    (5, 1056, 1408),
    (6, 1152, 1584),
    (7, 1267, 1800),
]

# Per-compute-tile effective Ops/clk by architecture and workload
# - GEMM presets reflect silicon MAC/clk * 2 (from aie_api/detail/aie2p/mmul_*.hpp)
# - flashattention reflects instruction-counted fused-kernel ceiling (Wang et al., arXiv:2609.21264 §5.2)
WORKLOAD_OPS_PER_TILE_CLK: dict[str, dict[str, float]] = {
    "xdna2": {
        "gemm-int8": 1024.0,         # 8x8x8 = 512 MAC/clk
        "gemm-bfp16": 1024.0,        # 8x8x8 bfp16ebs8 = 512 MAC/clk
        "gemm-w4a8": 2048.0,         # 4x16x16 = 1024 MAC/clk
        "gemm-int16x8": 512.0,       # 4x8x8 = 256 MAC/clk (16-bit left operand)
        "gemm-bf16-native": 128.0,   # 8x1x8 mac_elem_64 = 64 MAC/clk (pure BF16 without BFP16 emulation)
        "flashattention": 202.0,     # Wang et al. §5.2: 1.07e6 FLOP / 5304 inst -> 8.4 TFLOP/s @ 1.3 GHz
    },
    "xdna1": {
        "gemm-int8": 512.0,          # 4x8x8 = 256 MAC/clk
        "gemm-bfp16": 256.0,         # XDNA 1 lacks bfp16; falls back to bf16 4x8x4 = 128 MAC/clk
        "gemm-w4a8": 1024.0,         # 4x16x8 = 512 MAC/clk
        "gemm-int16x8": 256.0,       # 4x4x8 = 128 MAC/clk
        "gemm-bf16-native": 256.0,   # 4x8x4 = 128 MAC/clk
        "flashattention": 64.2,      # Wang et al. §5.2: 1.06e6 FLOP / 16504 inst -> 1.03 TFLOP/s @ 1.0 GHz
    },
}


def parse_dtype_bytes(val: str | float | int) -> float:
    """Accept a dtype name (e.g. 'bfp16ebs8', 'q4_1', 'bf16') or positive float byte size."""
    if isinstance(val, (int, float)):
        if val <= 0:
            raise ValueError(f"Element bytes must be > 0, got {val}")
        return float(val)
    key = str(val).strip().lower()
    if key in DTYPE_BYTES_MAP:
        return DTYPE_BYTES_MAP[key]
    try:
        parsed = float(key)
    except ValueError as exc:
        valid = ", ".join(sorted(DTYPE_BYTES_MAP))
        raise argparse.ArgumentTypeError(
            f"Unknown dtype/bytes '{val}'. Use a positive number or one of: {valid}"
        ) from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError(f"Element bytes must be > 0, got {val}")
    return parsed


def calc_l1_gemm(
    m: int,
    k: int,
    n: int,
    ty_a: float = 1.0,
    ty_b: float = 1.0,
    ty_c: float = 1.0,
    buf_a: int = 2,
    buf_b: int = 2,
    buf_c: int = 1,
    usable_bytes: int = L1_USABLE_BYTES,
) -> dict[str, Any]:
    """Check Compute Tile L1 footprint and compute/data-reuse metrics for a GEMM micro-tile."""
    bytes_a = math.ceil(buf_a * m * k * ty_a)
    bytes_b = math.ceil(buf_b * k * n * ty_b)
    bytes_c = math.ceil(buf_c * m * n * ty_c)
    total = bytes_a + bytes_b + bytes_c
    fits = total <= usable_bytes
    # Tile-level operational intensity ignoring K-outer reuse of C (one A+B load per tile)
    tile_ops = 2 * m * k * n
    tile_io_ab = m * k * ty_a + k * n * ty_b
    oi_tile_ab = tile_ops / tile_io_ab if tile_io_ab > 0 else 0.0
    banks_needed = (total + L1_BANK_BYTES - 1) // L1_BANK_BYTES

    advice: list[str] = []
    if not fits:
        advice.append(
            f"超出单核可用 L1 上限 ({total / 1024:.2f} KiB > {usable_bytes / 1024:.2f} KiB)："
            "优先将输出 C 改为单缓冲 (buf_c=1)，或按原生 mmul 粒度缩小 k/m/n。"
        )
    if buf_c >= 2:
        advice.append("输出 C 使用了双缓冲；若 K 维归约较长，改为单缓冲通常可释放空间换取更大 (m, n) 分块。")
    if fits and banks_needed <= 4:
        advice.append("建议启用 bank-aware 缓冲分配，使并发的 2×512b Load / 1×512b Store / DMA 落入 4 个独立 16 KiB Bank。")

    return {
        "tile": {"m": m, "k": k, "n": n},
        "element_bytes": {"A": ty_a, "B": ty_b, "C": ty_c},
        "bytes": {"A": bytes_a, "B": bytes_b, "C": bytes_c, "total": total},
        "kib": {
            "A": round(bytes_a / 1024, 2),
            "B": round(bytes_b / 1024, 2),
            "C": round(bytes_c / 1024, 2),
            "total": round(total / 1024, 2),
            "limit": round(usable_bytes / 1024, 2),
            "headroom": round((usable_bytes - total) / 1024, 2),
        },
        "fits_l1": fits,
        "tile_ops": tile_ops,
        "oi_ab_ops_per_byte": round(oi_tile_ab, 2),
        "advice": advice,
    }


def calc_l2_kv(
    lk_mt: int,
    head_dim: int,
    kv_heads: int = 1,
    dtype_bytes: float = 2.0,
    pingpong: bool = True,
    memtile_bytes: int = MEMTILE_BYTES,
) -> dict[str, Any]:
    """Calculate MemTile L2 footprint for K+V staging buffers."""
    per_token_kv = 2 * head_dim * kv_heads * dtype_bytes  # K and V
    single_buf = math.ceil(lk_mt * per_token_kv)
    buffers = 2 if pingpong else 1
    total = single_buf * buffers
    headroom = memtile_bytes - total
    fits = headroom > 0  # Strictly >0 so Q/O staging has room

    advice: list[str] = []
    if total >= memtile_bytes:
        advice.append(
            f"K+V 暂存已占满或超过单颗 MemTile ({total / 1024:.1f} KiB / {memtile_bytes / 1024:.1f} KiB)，"
            "无法留出 Q/O 缓冲空间；请将 lk_mt 减半或按单 KV head 分轮处理。"
        )
    elif headroom < 64 * 1024:
        advice.append(
            f"MemTile 剩余空间仅 {headroom / 1024:.1f} KiB，请确认 Q/O 与路由缓冲足够，或考虑跨列邻接借容（前 4 通道）。"
        )

    return {
        "params": {
            "lk_mt": lk_mt,
            "head_dim": head_dim,
            "kv_heads": kv_heads,
            "dtype_bytes": dtype_bytes,
            "pingpong": pingpong,
        },
        "kib": {
            "per_token_kv": round(per_token_kv / 1024, 3),
            "single_buffer": round(single_buf / 1024, 2),
            "total_kv": round(total / 1024, 2),
            "memtile_limit": round(memtile_bytes / 1024, 2),
            "remaining_for_qo": round(headroom / 1024, 2),
        },
        "fits_with_qo_headroom": fits,
        "advice": advice,
    }


def calc_roofline(
    flops: float,
    bytes_l1: float,
    bytes_l2: float,
    bytes_ddr: float,
    arch: str = "xdna2",
    workload: str = "gemm-bfp16",
    cols: int | None = None,
    ops_per_tile_clk: float | None = None,
    hclk_mhz: float | None = None,
    ddr_bw_gbs: float | None = None,
) -> dict[str, Any]:
    """Classify bottleneck across L1, L2 (MemTile), and Shim/DDR Roofline levels.

    One-way DMA bandwidth per cycle per column, with B = 8 bytes per channel on XDNA 2
    (AIE2P, 64-bit streams) and 4 bytes on XDNA 1 (AIE2, 32-bit streams):
      - Compute Tile L1: 4 cores/col * 2 in-ch * B = 64 B/clk/col on XDNA 2
      - MemTile L2:      1 tile/col  * 6 ch    * B = 48 B/clk/col on XDNA 2
      - ShimTile:        1 tile/col  * 2 ch    * B = 16 B/clk/col on XDNA 2
    The MemTile and ShimTile widths are inferred from the shared stream switch, not measured.
    On-chip ridge points are therefore frequency-invariant and depend on ops_per_tile_clk!
    """
    eff_cols = cols if cols is not None else (8 if arch == "xdna2" else 4)
    cores_per_col = 4
    total_cores = eff_cols * cores_per_col

    if ops_per_tile_clk is not None:
        tile_ops_clk = float(ops_per_tile_clk)
        wl_label = f"custom({tile_ops_clk:g} Ops/clk/tile)"
    else:
        tile_ops_clk = WORKLOAD_OPS_PER_TILE_CLK[arch][workload]
        wl_label = workload

    chip_ops_clk = total_cores * tile_ops_clk
    # Per-cycle DMA bandwidth ceilings across active columns
    ch_bytes = DMA_BYTES_PER_CLK[arch]
    bw_l1_clk = eff_cols * cores_per_col * 2 * ch_bytes
    bw_l2_clk = eff_cols * 6 * ch_bytes
    bw_shim_clk = eff_cols * 2 * ch_bytes

    ridges: dict[str, float] = {
        "l1": round(chip_ops_clk / bw_l1_clk, 1),
        "l2": round(chip_ops_clk / bw_l2_clk, 1),
        "ddr": round(chip_ops_clk / bw_shim_clk, 1),
    }

    # Optional real LPDDR5X ceiling override at given HCLK when lower than theoretical Shim DMA
    ddr_model = "shim_dma_theoretical"
    if ddr_bw_gbs is not None and ddr_bw_gbs > 0:
        eff_hclk = hclk_mhz if hclk_mhz is not None else (1300.0 if arch == "xdna2" else 1000.0)
        chip_tops = chip_ops_clk * eff_hclk / 1e6  # TOps/s (1e12 ops/s)
        shim_bw_gbs = bw_shim_clk * eff_hclk / 1e3
        eff_ddr_bw = min(ddr_bw_gbs, shim_bw_gbs)
        ridges["ddr"] = round((chip_tops * 1000.0) / eff_ddr_bw, 1)
        ddr_model = f"effective_ddr({eff_ddr_bw:.1f} GB/s @ {eff_hclk:.0f} MHz)"

    levels: dict[str, dict[str, Any]] = {}
    limiting_ratios: list[tuple[float, str]] = []

    for lvl, b in (("l1", bytes_l1), ("l2", bytes_l2), ("ddr", bytes_ddr)):
        if b <= 0:
            levels[lvl] = {"oi": None, "ridge": ridges[lvl], "status": "skipped"}
            continue
        oi = flops / b
        ratio = oi / ridges[lvl]
        bound = "memory_bound" if oi < ridges[lvl] else "compute_bound"
        levels[lvl] = {
            "oi_ops_per_byte": round(oi, 2),
            "ridge_ops_per_byte": ridges[lvl],
            "ratio_to_ridge": round(ratio, 3),
            "status": bound,
        }
        limiting_ratios.append((ratio, lvl))

    bottleneck = "compute_bound"
    if limiting_ratios:
        min_ratio, min_lvl = min(limiting_ratios, key=lambda x: x[0])
        if min_ratio < 1.0:
            bottleneck = f"{min_lvl}_bandwidth_bound"

    advice: list[str] = []
    if bottleneck == "l2_bandwidth_bound":
        advice.append("撞上 MemTile L2 带宽墙：避免中间张量回写 L2，尝试在 Compute Tile L1 内融合或用 512-bit Cascade 跨核归约。")
    elif bottleneck == "ddr_bandwidth_bound":
        advice.append("撞上 Shim/DDR 主存带宽墙：增大单核 (m, n) 分块与硬件广播复用、压缩权重精度（如 Q4_1/BFP16），并增大 Shim 连续突发 k_mt。")
    elif bottleneck == "l1_bandwidth_bound":
        advice.append("撞上 L1 带宽墙：增大寄存器累加复用（寄存器分块）或减少无效 L1 往返。")
    else:
        advice.append("三层算术强度均跨过当前工作负载拐点，进入算力受限区：重点优化 7-Way VLIW 软件流水（II=1）与 4-Bank 零冲突排布。")

    return {
        "arch": arch,
        "workload": wl_label,
        "cols": eff_cols,
        "ops_per_tile_clk": tile_ops_clk,
        "ddr_model": ddr_model,
        "levels": levels,
        "primary_bottleneck": bottleneck,
        "advice": advice,
    }


def calc_tops(cols: int = 8, hclk_mhz: float | None = None, macs_per_core: int = 512, cores_per_col: int = 4) -> dict[str, Any]:
    """Compute peak TOPS via amdxdna formula: 4096 * cols * hclk / 1e6 (plus full DPM 0..7 table)."""
    ops_per_col_clk = cores_per_col * macs_per_core * 2
    ops_per_chip_clk = ops_per_col_clk * cols
    if hclk_mhz is not None:
        exact = ops_per_chip_clk * hclk_mhz / 1e6
        points = [
            {
                "hclk_mhz": hclk_mhz,
                "tops": round(exact, 2),
                "driver_int_tops": int(exact),
            }
        ]
    else:
        points = []
        for dpm, npuclk, hclk in NPU4_DPM_CLK_TABLE:
            exact = ops_per_chip_clk * hclk / 1e6
            points.append(
                {
                    "dpm": dpm,
                    "npuclk_mhz": npuclk,
                    "hclk_mhz": hclk,
                    "tops": round(exact, 2),
                    "driver_int_tops": int(exact),
                }
            )
    return {
        "cols": cols,
        "cores_total": cols * cores_per_col,
        "macs_per_core_clk": macs_per_core,
        "ops_per_chip_clk": ops_per_chip_clk,
        "points": points,
    }


def _print_result(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for k, v in data.items():
            print(f"{k}: {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="AMD XDNA 2 (AIE2P) kernel resource & Roofline calculator")
    p.add_argument("--json", action="store_true", help="Output structured JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("l1-gemm", help="Check Compute Tile 63 KiB L1 GEMM buffer budget")
    p1.add_argument("--m", type=int, required=True)
    p1.add_argument("--k", type=int, required=True)
    p1.add_argument("--n", type=int, required=True)
    p1.add_argument("--ty-a", type=parse_dtype_bytes, default=1.0, help="Element bytes or dtype for A (e.g. int8, bfp16ebs8, bf16, q4_1, 1.125)")
    p1.add_argument("--ty-b", type=parse_dtype_bytes, default=1.0, help="Element bytes or dtype for B")
    p1.add_argument("--ty-c", type=parse_dtype_bytes, default=1.0, help="Element bytes or dtype for C")
    p1.add_argument("--buf-a", type=int, default=2, help="Buffer count for A (default: 2 ping-pong)")
    p1.add_argument("--buf-b", type=int, default=2, help="Buffer count for B (default: 2 ping-pong)")
    p1.add_argument("--buf-c", type=int, default=1, help="Buffer count for C (default: 1 single-buffered)")

    p2 = sub.add_parser("l2-kv", help="Check MemTile 512 KiB L2 KV staging budget")
    p2.add_argument("--lk-mt", type=int, required=True, help="KV tokens staged per MemTile block")
    p2.add_argument("--head-dim", type=int, required=True, help="Attention head dimension")
    p2.add_argument("--kv-heads", type=int, default=1, help="KV heads concurrently staged (default: 1)")
    p2.add_argument("--dtype-bytes", type=parse_dtype_bytes, default=2.0, help="Bytes per element or dtype (default: bf16 / 2)")
    p2.add_argument("--pingpong", action="store_true", default=False, help="Double-buffer K+V in MemTile")

    p3 = sub.add_parser("roofline", help="Evaluate 3-level Roofline bottleneck (L1 / L2 / Shim-DDR)")
    p3.add_argument("--flops", type=float, required=True)
    p3.add_argument("--bytes-l1", type=float, default=0.0)
    p3.add_argument("--bytes-l2", type=float, default=0.0)
    p3.add_argument("--bytes-ddr", type=float, default=0.0)
    p3.add_argument("--arch", choices=("xdna2", "xdna1"), default="xdna2")
    p3.add_argument(
        "--workload",
        choices=("gemm-bfp16", "gemm-int8", "gemm-w4a8", "gemm-int16x8", "gemm-bf16-native", "flashattention"),
        default="gemm-bfp16",
        help="Compute ceiling preset (default: gemm-bfp16; use flashattention for Wang et al. 202 FLOP/clk ceiling)",
    )
    p3.add_argument("--cols", type=int, default=None, help="Active NPU columns (default: 8 for xdna2, 4 for xdna1)")
    p3.add_argument("--ops-per-tile-clk", type=float, default=None, help="Override effective Ops/clk per Compute Tile")
    p3.add_argument("--hclk", type=float, default=None, help="HCLK in MHz (used with --ddr-bw-gbs)")
    p3.add_argument("--ddr-bw-gbs", type=float, default=None, help="Optional measured effective LPDDR5X bandwidth (GB/s)")

    p4 = sub.add_parser("tops", help="Compute peak TOPS for given column count and HCLK")
    p4.add_argument("--cols", type=int, default=8)
    p4.add_argument("--hclk", type=float, default=None, help="HCLK in MHz (omit to print full npu4 DPM 0..7 table)")
    p4.add_argument("--macs-per-core", type=int, default=512, help="MAC/clk per core (512 INT8/BFP16, 1024 INT8xINT4)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "l1-gemm":
        res = calc_l1_gemm(args.m, args.k, args.n, args.ty_a, args.ty_b, args.ty_c, args.buf_a, args.buf_b, args.buf_c)
    elif args.cmd == "l2-kv":
        res = calc_l2_kv(args.lk_mt, args.head_dim, args.kv_heads, args.dtype_bytes, args.pingpong)
    elif args.cmd == "roofline":
        res = calc_roofline(
            args.flops,
            args.bytes_l1,
            args.bytes_l2,
            args.bytes_ddr,
            args.arch,
            args.workload,
            args.cols,
            args.ops_per_tile_clk,
            args.hclk,
            args.ddr_bw_gbs,
        )
    else:
        res = calc_tops(args.cols, args.hclk, args.macs_per_core)
    _print_result(res, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
