#!/usr/bin/env python3
"""Parse xrt-smi output or NPU clock/throughput parameters to diagnose DPM throttling & DDR bandwidth.

Standard library only (Python 3.11+).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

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
TURBO_HCLK_MHZ = NPU4_DPM_CLK_TABLE[-1][2]


def parse_xrt_smi_text(text: str) -> dict[str, Any]:
    """Extract NPU device table, topology, columns, power mode, and versions from real xrt-smi output.

    Supports both plain `xrt-smi examine` (table format: |[bdf] |Name |Arch |6x8 |)
    and full `xrt-smi examine -r all` / `-r platform` reports.
    """
    info: dict[str, Any] = {}

    # 1. Parse `Device(s) Present` table row: |[0000:c7:00.1]  |NPU Strix  |aie2p  |6x8  |
    m_row = re.search(
        r"^\|\s*\[?([0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-9a-fA-F])\]?\s*"
        r"\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([0-9]+x[0-9]+)\s*\|",
        text,
        re.M,
    )
    if m_row:
        info["bdf"] = m_row.group(1).strip()
        info["device_name"] = m_row.group(2).strip()
        info["architecture"] = m_row.group(3).strip()
        info["topology"] = m_row.group(4).strip()
        _, col_str = info["topology"].lower().split("x", 1)
        info["cols"] = int(col_str)

    # 2. Explicit `Topology : 6x8` & `Total Columns : 8` (from `-r all` / `-r platform`)
    m_topo = re.search(r"Topology\s*:\s*([0-9]+x[0-9]+)", text, re.I)
    if m_topo:
        info["topology"] = m_topo.group(1)
        if "cols" not in info:
            _, col_str = info["topology"].lower().split("x", 1)
            info["cols"] = int(col_str)

    m_cols = re.search(r"Total\s+Columns\s*:\s*(\d+)", text, re.I)
    if m_cols:
        info["cols"] = int(m_cols.group(1))

    # 3. Optional clock line (if present in telemetry/custom output)
    m_hclk = re.search(r"(?:HCLK|NPU\s*Clock|Clock\s*Freq(?:uency)?)\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)\s*MHz", text, re.I)
    if m_hclk:
        info["hclk_mhz"] = float(m_hclk.group(1))

    # 4. Firmware, driver, XRT version, and Power Mode
    m_fw = re.search(r"(?:NPU\s+)?Firmware\s+Version\s*:\s*([^\s]+)", text, re.I)
    if m_fw:
        info["firmware_version"] = m_fw.group(1)

    m_xdna = re.search(r"amdxdna\s+Version\s*:\s*([^\s,]+)", text, re.I)
    if m_xdna:
        info["amdxdna_version"] = m_xdna.group(1)

    m_xrt = re.search(r"^\s*Version\s*:\s*([0-9]+\.[0-9]+\.[0-9]+)", text, re.M)
    if m_xrt:
        info["xrt_version"] = m_xrt.group(1)

    m_mode = re.search(r"Power\s+Mode\s*:\s*([^\n]+)", text, re.I)
    if m_mode:
        info["power_mode"] = m_mode.group(1).strip()

    return info


def diagnose_npu(
    cols: int = 8,
    hclk_mhz: float | None = None,
    weights_gb: float | None = None,
    kv_read_mb: float = 0.0,
    measured_tps: float | None = None,
    ddr_bw_gbs: float = 50.0,
    power_mode: str | None = None,
) -> dict[str, Any]:
    """Evaluate DPM throttling status, power mode, and Decode memory-bandwidth ceiling."""
    ops_per_clk = 4096 * cols  # 4 cores/col * 512 MAC * 2 ops/MAC * cols
    peak_dpm_tops = round(ops_per_clk * TURBO_HCLK_MHZ / 1e6, 2)
    findings: list[str] = []

    clock_summary: dict[str, Any] = {
        "cols": cols,
        "turbo_peak_tops_1800mhz": peak_dpm_tops,
        "turbo_driver_int_tops": int(ops_per_clk * TURBO_HCLK_MHZ / 1e6),
    }
    if power_mode:
        clock_summary["power_mode"] = power_mode

    if hclk_mhz is not None:
        cur_tops = round(ops_per_clk * hclk_mhz / 1e6, 2)
        ratio = cur_tops / peak_dpm_tops if peak_dpm_tops > 0 else 0.0
        clock_summary.update(
            {
                "current_hclk_mhz": hclk_mhz,
                "current_tops": cur_tops,
                "driver_int_tops": int(ops_per_clk * hclk_mhz / 1e6),
                "ratio_to_turbo_peak": round(ratio, 3),
            }
        )
        if hclk_mhz <= 1100:
            findings.append(
                f"当前 HCLK={hclk_mhz:.0f} MHz（约 {cur_tops} TOPS，仅占满频 {peak_dpm_tops} TOPS 的 {ratio*100:.0f}%）："
                "疑似处于低 DPM 限频档位（如 DPM 0/1 能效墙），计算密集阶段（Prefill）会明显掉速；可尝试 `xrt-smi configure --pmode performance|turbo`。"
            )
        elif hclk_mhz < 1500:
            findings.append(
                f"当前 HCLK={hclk_mhz:.0f} MHz（约 {cur_tops} TOPS）：处于中高功耗均衡档位（DPM 2–5）。"
            )
        else:
            findings.append(
                f"当前 HCLK={hclk_mhz:.0f} MHz（约 {cur_tops} TOPS）：已接近或达到高性能档位（DPM 6–7）。"
            )
    elif power_mode and power_mode.lower() in {"default", "powersaver", "balanced"}:
        findings.append(
            f"当前 Power Mode={power_mode}（Linux `xrt-smi examine -r all` 默认不打印实时 HCLK）："
            "若 Prefill 算力密集阶段吞吐不及预期，建议先用 `xrt-smi configure --pmode performance` 或 `turbo` 排除默认能效墙限频。"
        )

    decode_summary: dict[str, Any] | None = None
    if weights_gb is not None and weights_gb > 0:
        bytes_per_token_gb = weights_gb + kv_read_mb / 1024.0
        ceiling_tps = ddr_bw_gbs / bytes_per_token_gb
        decode_summary = {
            "active_bytes_read_per_token_gb": round(bytes_per_token_gb, 3),
            "assumed_effective_ddr_bw_gbs": ddr_bw_gbs,
            "ddr_ceiling_tps": round(ceiling_tps, 2),
        }
        if measured_tps is not None and measured_tps > 0:
            eff_bw = measured_tps * bytes_per_token_gb
            bw_util = eff_bw / ddr_bw_gbs if ddr_bw_gbs > 0 else 0.0
            decode_summary.update(
                {
                    "measured_tps": measured_tps,
                    "achieved_bw_gbs": round(eff_bw, 2),
                    "ddr_bw_utilization": round(bw_util, 3),
                }
            )
            if bw_util >= 0.75:
                findings.append(
                    f"Decode 实测有效带宽约 {eff_bw:.1f} GB/s（达设定 DDR 上限的 {bw_util*100:.0f}%）："
                    "已贴近主存物理带宽墙，继续微调单核指令收益有限，优先考虑量化压缩、KV 共享/裁剪或投机解码。"
                )
            elif bw_util >= 0.45:
                findings.append(
                    f"Decode 实测有效带宽约 {eff_bw:.1f} GB/s（利用率 {bw_util*100:.0f}%）："
                    "存在一定调度/突发碎片或跨 xclbin 切换开销，建议排查 runlist、pre_load_run 重叠与 Shim 连续突发长度。"
                )
            else:
                findings.append(
                    f"Decode 实测有效带宽仅 {eff_bw:.1f} GB/s（利用率 {bw_util*100:.0f}%）："
                    "明显存在非带宽瓶颈！重点排查是否误用 safe_run() 整块 sync、逐层同步回 CPU、开启抢占退化或严重限频。"
                )

    return {
        "clock": clock_summary,
        "decode_bandwidth": decode_summary,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Diagnose XDNA 2 DPM throttling and Decode DDR bandwidth utilization")
    p.add_argument("--xrt-smi-file", default=None, help="Optional text file containing `xrt-smi examine -r all` output")
    p.add_argument("--cols", type=int, default=None, help="NPU column count (default: parsed from xrt-smi or 8)")
    p.add_argument("--hclk", type=float, default=None, help="Observed HCLK in MHz")
    p.add_argument("--power-mode", default=None, help="Observed power mode (e.g. default, balanced, performance, turbo)")
    p.add_argument("--weights-gb", type=float, default=None, help="Active model weights read per decode step (GB)")
    p.add_argument("--kv-read-mb", type=float, default=0.0, help="Active KV cache read per decode step (MB)")
    p.add_argument("--measured-tps", type=float, default=None, help="Measured decode throughput (tokens/s)")
    p.add_argument("--ddr-bw-gbs", type=float, default=50.0, help="Effective platform LPDDR5X bandwidth (GB/s)")
    p.add_argument("--json", action="store_true", help="Output JSON")
    args = p.parse_args(argv)

    parsed: dict[str, Any] = {}
    if args.xrt_smi_file:
        text = Path(args.xrt_smi_file).read_text(encoding="utf-8", errors="replace")
        parsed = parse_xrt_smi_text(text)

    cols = args.cols if args.cols is not None else int(parsed.get("cols", 8))
    hclk = args.hclk if args.hclk is not None else parsed.get("hclk_mhz")
    pmode = args.power_mode if args.power_mode is not None else parsed.get("power_mode")
    report = diagnose_npu(cols, hclk, args.weights_gb, args.kv_read_mb, args.measured_tps, args.ddr_bw_gbs, pmode)
    if parsed:
        report["parsed_xrt_smi"] = parsed

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for k, v in report.items():
            if v is not None:
                print(f"{k}: {json.dumps(v, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
