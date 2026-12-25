# workflow-skills

**English** | [简体中文](./README_zh.md)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square)
![Dependencies](https://img.shields.io/badge/Dependencies-stdlib%20only-2ea44f?style=flat-square)
![Compatible](https://img.shields.io/badge/Agents-Copilot%20CLI%20%7C%20Codex%20CLI-2f80ed?style=flat-square)
![Skills](https://img.shields.io/badge/Skills-19-6f42c1?style=flat-square)

A self-contained, layered repository of reusable AI Agent Skills designed for **GitHub Copilot CLI** and **OpenAI Codex CLI**.

Skills are organized by domain under `skills/` and mounted as flat symlinks into `~/.agents/skills/` (or a project's `.agents/skills/`) via declarative TOML profiles and a pure-stdlib Python toolchain.

## Layering

- **`skills/common/`** — Cross-project AI-Infra analysis and general engineering workflows
- **`skills/writing/`** — Technical writing, MkDocs formatting, and hand-drawn SVG diagramming
- **`skills/vllm/`** — Hardware-agnostic vLLM source learning, model/feature tutorials, and PR workflows
- **`skills/rocm-rdna/`** — AMD ROCm & consumer/APU RDNA (`gfx1150` / `gfx1151` / `gfx1153`) workflows
- **`skills/fastflowlm/`** — Open-source FastFlowLM (`flm-dev-kit`) and AMD XDNA 2 NPU workflows

## Skills Catalog

| Layer | Skill | Description | Default Mount |
| --- | --- | --- | --- |
| `common` | [model-architecture-diagram](skills/common/model-architecture-diagram/SKILL.md) | Look up public original architecture references, verify model configs/source, and render editable Chinese SVGs via `sketch-svg` | Global |
| `common` | [model-compute-simulation](skills/common/model-compute-simulation/SKILL.md) | Build operator-level compute templates and estimate tensor shapes, FLOPs, and MFU (NVIDIA, MI355X, and RDNA `gfx1151`/`gfx1150`/`gfx1103`) with trace validation | Global |
| `common` | [llm-torch-profiler-analysis](skills/common/llm-torch-profiler-analysis/SKILL.md) | Analyze Torch Profiler Chrome traces to produce kernel attribution, overlap opportunity, and fusion candidate tables | Global |
| `common` | [torch-profiler-layer-track](skills/common/torch-profiler-layer-track/SKILL.md) | Add verified 0-based `L0/L1/...` layer guides and compact GPU display lanes (<= 10 per device) for Perfetto without altering timestamps | Global |
| `common` | [llm-serving-capacity-planner](skills/common/llm-serving-capacity-planner/SKILL.md) | Parse vLLM / SGLang startup logs to break down weight, KV cache, and graph memory usage and estimate max concurrency (including ROCm UMA) | Global |
| `common` | [inference-perf-tuning](skills/common/inference-perf-tuning/SKILL.md) | General tuning workflow for inference frameworks and operator libraries: baseline, time floor and roofline, layered profiling, configuration checks, candidate ranking, optimization and ablation; also locates the skills shipped by vLLM, vLLM-Omni, SGLang, llama.cpp and AITER | Global |
| `common` | [perf-optimize-report](skills/common/perf-optimize-report/SKILL.md) | Turn performance work into a Chinese tutorial: compute flow, Roofline with MFU/MBU, expanded swimlanes, the reason behind each change and cumulative gains, plus a zero-dependency SVG bar chart script | Global |
| `writing` | [mkdocs-tech-note](skills/writing/mkdocs-tech-note/SKILL.md) | Write MkDocs Material technical notes in a theory or an engineering style, with dedicated guides for kernels, framework overviews and feature comparisons, plus note, source-link and page checkers | Global + Notes repo |
| `writing` | [pr-deep-dive-note](skills/writing/pr-deep-dive-note/SKILL.md) | Turn single or linked GitHub PRs into structured Chinese deep-dive notes covering optimization design, source walkthroughs, and measured gains with editable SVG figures | Global |
| `writing` | [sketch-svg](skills/writing/sketch-svg/SKILL.md) | Create and refine editable Excalidraw/Rough.js hand-drawn technical SVGs with embedded Comic Shanns + LXGW WenKai fonts, a drawing kit, a kernel compute-flow layout, a build-and-lint script, and 6 bundled exemplars | Global |
| `writing` | [mkdocs-admonitions](skills/writing/mkdocs-admonitions/SKILL.md) | Structure and polish MkDocs Material native admonitions (`!!!`) and collapsible blocks (`???`) with HTML render verification | Notes repo (`profiles/notes.toml`) |
| `writing` | [mkdocs-callchain](skills/writing/mkdocs-callchain/SKILL.md) | Maintain the interactive call-chain, framework compute-flow and kernel compute-flow pages of the notes site: choosing a form, standard workflow, content patterns, acceptance list | Notes repo (`profiles/notes.toml`) |
| `writing` | [mkdocs-model-structure](skills/writing/mkdocs-model-structure/SKILL.md) | Turn a hand-drawn whole-network poster into a clickable model structure page: parts and modules, parameter and FLOP accounting, patterns for common modules, and a click-through checker | Notes repo (`profiles/notes.toml`) |
| `vllm` | [vllm-feature-tutorial](skills/vllm/vllm-feature-tutorial/SKILL.md) | Write Chinese source-level tutorials for vLLM as a whole, a feature or a subsystem by following one real request, including on/off comparisons and measurement rules | Global |
| `vllm` | [vllm-model-tutorial](skills/vllm/vllm-model-tutorial/SKILL.md) | Write human-readable Chinese model-architecture tutorials focused on structural design, dataflow, and key vLLM source mappings with editable SVG diagrams | Global |
| `vllm` | [vllm-pr-desc-generator](skills/vllm/vllm-pr-desc-generator/SKILL.md) | Generate concise, final-state English PR titles and descriptions matching vLLM's PR template from local git diffs or GitHub PRs | Global |
| `rocm-rdna` | [rdna-kernel-analysis](skills/rocm-rdna/rdna-kernel-analysis/SKILL.md) | Analyze and tune Triton / HIP / AITER kernels on RDNA: measured ceilings, Roofline with MFU/MBU, ATT swimlanes, ISA comparison and single-variable experiments | Global |
| `fastflowlm` | [xdna2-kernel-design](skills/fastflowlm/xdna2-kernel-design/SKILL.md) | Design and optimize AMD XDNA 2 (AIE2P) spatial dataflow kernels (`mlir-aie` / IRON / `FLM_Xclbin`) with a bundled L1/L2/Roofline/TOPS budget calculator | Global |
| `fastflowlm` | [flm-devkit-workflow](skills/fastflowlm/flm-devkit-workflow/SKILL.md) | End-to-end `FastFlowLM` / `flm-dev-kit` build, static contract precheck (`-Wl,-Bsymbolic-functions`, RTP lock, `causal_lm` ABI, XRT BO), and upstream CI swap PR workflow | Global |
| `fastflowlm` | [flm-npu-debugging-and-profiling](skills/fastflowlm/flm-npu-debugging-and-profiling/SKILL.md) | Triage XDNA 2 NPU and FastFlowLM hangs (ERT != 4), garbled output, DPM clock throttling, and decode memory-bandwidth ceilings with an `xrt-smi` profiler script | Global |

## Repository Layout

```text
workflow-skills/
├── AGENTS.md                 # Repository authoring & agent collaboration rules
├── README.md                 # English documentation (default)
├── README_zh.md              # Simplified Chinese documentation
├── docs/
│   └── authoring-guide.md    # Skill authoring, bilingual descriptions, and dual-CLI compatibility guide
├── profiles/
│   ├── default.toml          # Default global mount profile
│   └── notes.toml            # Project-scoped mount profile for MkDocs notes repos
├── scripts/
│   ├── skill_lib.py          # Shared profile/frontmatter discovery library (Python 3.11+ stdlib)
│   ├── sync.py               # Flat symlink sync tool (global, project-local, --status, --clean, --exclude-git)
│   ├── validate.py           # Frontmatter, link, portability, and Codex context-budget validator
│   └── new_skill.py          # Skill scaffold generator
├── skills/
│   ├── common/               # L1: Cross-project AI-Infra & general engineering skills
│   ├── writing/              # L2: Technical writing, formatting, and SVG diagramming skills
│   ├── vllm/                 # L3a: Hardware-agnostic vLLM learning & contribution skills
│   ├── rocm-rdna/            # L3b: ROCm / RDNA platform workflows
│   └── fastflowlm/           # L3c: FastFlowLM / XDNA 2 NPU workflows
└── tests/
    └── test_scripts.py       # Unit & regression test suite
```

## Quick Start

Requires **Python 3.11+** (standard library only, no `pip install` needed).

### 1. Validate Skills & Profiles

```bash
python3 scripts/validate.py --profile profiles/default.toml --strict
```

### 2. Sync to Copilot CLI & Codex CLI

Both GitHub Copilot CLI and OpenAI Codex CLI natively discover symlinked skills in `~/.agents/skills/<skill-name>/SKILL.md`.

```bash
# Preview mount actions without touching disk
python3 scripts/sync.py --dry-run

# Sync default profile into ~/.agents/skills/
python3 scripts/sync.py

# Inspect current mount health (broken, drifted, or unmanaged entries)
python3 scripts/sync.py --status

# Remove only symlinks managed by this repository
python3 scripts/sync.py --clean
```

### 3. Project-Local Mount (Without Polluting Git Status)

Mount repository-specific skills (such as `mkdocs-admonitions`) into a target project's `.agents/skills/` and register managed entries in `.git/info/exclude`:

```bash
python3 scripts/sync.py \
  --profile profiles/notes.toml \
  --target /path/to/notes-repo/.agents/skills \
  --exclude-git
```

### 4. Scaffold a New Skill

```bash
# Create a standard Chinese skill skeleton under a layer
python3 scripts/new_skill.py fastflowlm flm-build-verify --resources references,scripts

# Create an explicit-only skill (/name and $name) synchronized for both Copilot and Codex
python3 scripts/new_skill.py rocm-rdna rdna-roofline-triage --explicit-only
```

## Development & Verification

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate.py --profile profiles/default.toml --strict
python3 scripts/validate.py --profile profiles/notes.toml --strict
python3 scripts/sync.py --dry-run
```