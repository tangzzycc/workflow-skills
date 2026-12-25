#!/bin/bash
# Run one GPU job at a time, and only while no other process uses the GPU.
#
#   gpu_lock.sh COMMAND [ARGS...]
#
# Parallel agents share one lock file (GPU_LOCK_FILE, default /tmp/gpu-notes.lock). On a UMA machine CPU
# load also takes memory bandwidth, so run builds and browser checks through the same lock.
if [ $# -eq 0 ]; then sed -n '2,7p' "$0"; exit 2; fi
kfd=/sys/class/kfd/kfd/proc
exec 9>"${GPU_LOCK_FILE:-/tmp/gpu-notes.lock}"
flock 9
idle=0
while [ "$idle" -lt 3 ]; do
  if [ -n "$(ls "$kfd" 2>/dev/null)" ]; then idle=0; sleep 5; else idle=$((idle + 1)); sleep 1; fi
done
"$@"
rc=$?
sleep 1
[ -n "$(ls "$kfd" 2>/dev/null)" ] && echo "WARNING: another process is on the GPU, results may be affected" >&2
exit $rc
