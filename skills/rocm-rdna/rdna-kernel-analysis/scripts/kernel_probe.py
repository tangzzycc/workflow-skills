"""Time a GPU kernel and inspect the instructions Triton generated for it.

Import it from a benchmark script:

    from kernel_probe import capture_kernels, graph_time, isa_stats
    median, low, high = graph_time(lambda: my_op(x, w))     # microseconds per call

    kernels = capture_kernels()                             # from here on Triton compiles but does not launch
    my_op(x, w, num_stages=1); my_op(x, w, num_stages=3)
    print([isa_stats(k)["hash"] for _, k in kernels])       # equal hashes: the parameter changed nothing

Needs torch with ROCm; capture_kernels and isa_stats also need triton.
"""
from __future__ import annotations

import collections
import hashlib
import os
import re
import statistics
import time
import warnings

KFD_PROC = "/sys/class/kfd/kfd/proc"
MEMORY_OPS = ("buffer_", "global_", "flat_", "scratch_", "ds_", "v_wmma", "v_dot", "s_barrier")


def other_gpu_processes() -> list[str]:
    if not os.path.isdir(KFD_PROC):
        return []
    return [p for p in os.listdir(KFD_PROC) if p.isdigit() and int(p) != os.getpid()]


def graph_time(fn, runs: int = 7, target_s: float = 0.03) -> tuple[float, float, float]:
    """Median, min and max microseconds per call. The calls run inside one HIP Graph, so CPU launch
    overhead is excluded; fn must not allocate a different amount of memory from call to call."""
    import torch

    for _ in range(3):
        fn()
    torch.cuda.synchronize()
    t = time.perf_counter()
    for _ in range(3):
        fn()
    torch.cuda.synchronize()
    n = max(3, min(400, int(target_s / max(1e-6, (time.perf_counter() - t) / 3))))
    graph = torch.cuda.CUDAGraph()
    with torch.cuda.graph(graph):
        for _ in range(n):
            fn()
    graph.replay()
    torch.cuda.synchronize()
    times = []
    for _ in range(runs):
        start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        start.record()
        graph.replay()
        end.record()
        torch.cuda.synchronize()
        times.append(start.elapsed_time(end) * 1000 / n)
    if other_gpu_processes():
        warnings.warn("another process is using the GPU, the timing may be off")
    return statistics.median(times), min(times), max(times)


def capture_kernels() -> list[tuple[str, object]]:
    """Make every later Triton launch in this process compile only. Returns the list that collects
    (kernel name, compiled kernel). Do not time anything in the same process afterwards."""
    from triton.runtime.jit import JITFunction

    collected: list[tuple[str, object]] = []
    original = JITFunction.run

    def run(self, *args, **kwargs):
        kwargs["warmup"] = True
        kernel = original(self, *args, **kwargs)
        collected.append((self.fn.__name__, kernel))
        return kernel

    JITFunction.run = run
    return collected


def isa_stats(kernel) -> dict:
    """Instruction-stream hash, register use, spill, LDS and memory/WMMA instruction counts."""
    asm = kernel if isinstance(kernel, (str, bytes)) else kernel.asm["amdgcn"]
    asm = asm if isinstance(asm, str) else asm.decode()

    def number(pattern: str) -> int:
        m = re.search(pattern, asm)
        return int(m.group(1)) if m else -1

    body = [re.sub(r"\s*;.*", "", line).strip() for line in asm.split(".Lfunc_end0")[0].splitlines()]
    body = [line for line in body if line and not line.startswith(".") and not line.endswith(":")]
    ops = collections.Counter(line.split()[0] for line in body)
    return {
        "hash": hashlib.md5("\n".join(body).encode()).hexdigest()[:10],
        "instructions": len(body),
        "vgpr": number(r"\.vgpr_count:\s*(\d+)"),
        "waves_per_simd": number(r"; Occupancy: (\d+)"),
        "vgpr_spill": number(r"\.vgpr_spill_count:\s*(\d+)"),
        "scratch_bytes": number(r"\.private_segment_fixed_size:\s*(\d+)"),
        "lds_bytes": number(r"\.group_segment_fixed_size:\s*(\d+)"),
        "ops": {k: v for k, v in ops.most_common() if k.startswith(MEMORY_OPS)},
    }
