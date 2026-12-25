#!/bin/bash
# Capture one kernel dispatch: thread trace (ATT) plus instruction counters.
#
#   capture_att.sh OUT_DIR KERNEL_REGEX ITERATION COMMAND [ARGS...]
#
# ITERATION is the n-th launch of the matching kernel; pick one after warm-up and compilation.
# OUT_DIR is replaced. ATT records one Shader Engine by default and slows the kernel down, so take
# timings from a separate run.
set -u
if [ $# -lt 4 ]; then sed -n '2,8p' "$0"; exit 2; fi
out=$1 regex=$2 iteration=$3
shift 3
if [ -e "$out" ] && [ -z "$(ls "$out"/att* "$out"/ui_output* 2>/dev/null)" ]; then
  echo "refusing to replace $out: it does not look like an earlier capture" >&2; exit 2
fi
rm -rf "$out"; mkdir -p "$out"
common=(--kernel-include-regex "$regex" --kernel-iteration-range "$iteration" -d "$out")

rocprofv3 --att --kernel-trace --att-target-cu 1 --att-simd-select 0 "${common[@]}" -o att -- "$@" > "$out/att.log" 2>&1
rocprofv3 --pmc SQ_WAVES SQ_INSTS_VALU SQ_INSTS_LDS SQ_INSTS_SALU SQ_INSTS_SMEM -f csv "${common[@]}" -o pmc -- "$@" > "$out/pmc.log" 2>&1

n=$(find "$out" -maxdepth 1 -name 'ui_output*' | wc -l)
echo "$out: $n dispatches captured"
if [ "$n" -eq 0 ]; then echo "nothing captured, see $out/att.log" >&2; exit 1; fi
