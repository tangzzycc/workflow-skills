#!/usr/bin/env python3
"""Unit tests for workflow-skills scripts (skill_lib, sync, validate, new_skill)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import new_skill  # noqa: E402
import skill_lib  # noqa: E402
import sync  # noqa: E402
import validate  # noqa: E402


def _make_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    for layer in skill_lib.VALID_LAYERS:
        (repo / "skills" / layer).mkdir(parents=True, exist_ok=True)
    (repo / "profiles").mkdir(parents=True, exist_ok=True)
    return repo


def _write_skill(
    skill_dir: Path,
    name: str,
    description: str = "中文技能描述，含 vLLM / ROCm 英文触发词。",
    extra_frontmatter: str = "",
    body: str = "# Demo\n\n正文字段。\n",
) -> None:
    skill_dir.mkdir(parents=True, exist_ok=True)
    fm = f"---\nname: {name}\ndescription: >\n  {description}\n{extra_frontmatter}---\n\n{body}"
    (skill_dir / "SKILL.md").write_text(fm, encoding="utf-8")


def load_script(relative: str):
    import importlib.util

    path = skill_lib.REPO_ROOT / relative
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestFrontmatterParsing(unittest.TestCase):
    SAMPLE = """---
name: sample-skill
description: >
  中文说明第一行
  含 vLLM 关键词。
disable-model-invocation: true
---

# Body
"""

    def test_parse_frontmatter_default_and_stdlib(self) -> None:
        for force_stdlib in (False, True):
            fm = skill_lib.parse_frontmatter(self.SAMPLE, force_stdlib=force_stdlib)
            self.assertIsNone(fm.error)
            self.assertEqual(fm.data["name"], "sample-skill")
            self.assertIn("vLLM", fm.data["description"])
            self.assertIs(fm.data["disable-model-invocation"], True)
            self.assertIn("# Body", fm.body)

    def test_parse_openai_yaml_stdlib(self) -> None:
        raw = """interface:
  display_name: "Demo Skill"
policy:
  allow_implicit_invocation: false
"""
        data, err = skill_lib.parse_yaml_mapping(raw, force_stdlib=True)
        self.assertIsNone(err)
        assert data is not None
        self.assertEqual(data["interface"]["display_name"], "Demo Skill")
        self.assertIs(data["policy"]["allow_implicit_invocation"], False)


class TestNewSkillAndValidate(unittest.TestCase):
    def test_new_skill_and_validate_clean(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _make_repo(Path(td))
            created = new_skill.create_skill(
                "fastflowlm",
                "flm-build-verify",
                repo_root=repo,
                description="检查 FastFlowLM / XDNA2 构建与验证流程。",
                resources=["references", "scripts"],
                explicit_only=True,
            )
            self.assertTrue((created / "SKILL.md").is_file())
            self.assertTrue((created / "agents" / "openai.yaml").is_file())
            self.assertTrue((created / "references").is_dir())
            self.assertTrue((created / "scripts").is_dir())

            buf_out, buf_err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf_out), redirect_stderr(buf_err):
                rc = validate.validate_repo(repo, strict=True)
            self.assertEqual(rc, 0, msg=buf_out.getvalue() + buf_err.getvalue())

            # Duplicate name in another layer must fail
            with self.assertRaises(FileExistsError):
                new_skill.create_skill("common", "flm-build-verify", repo_root=repo)

    def test_validate_catches_broken_links_hardcoded_paths_and_misplaced(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _make_repo(Path(td))
            bad_skill = repo / "skills" / "vllm" / "bad-skill"
            _write_skill(
                bad_skill,
                "bad-skill",
                extra_frontmatter="disable-model-invocation: true\n",
                body=(
                    "See [missing](references/missing.md) and [ok](https://example.com).\n"
                    "```\n[ignored-in-fence](references/not-a-link.md)\n```\n"
                    "Run `python3 ~/.claude/skills/bad-skill/scripts/run.py`\n"
                    "Repo at /home/alice/project/vllm\n"
                ),
            )
            # Misplaced SKILL.md directly under skills/
            (repo / "skills" / "SKILL.md").write_text("---\nname: x\ndescription: y\n---\n", encoding="utf-8")

            buf_out, buf_err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf_out), redirect_stderr(buf_err):
                rc = validate.validate_repo(repo)
            self.assertEqual(rc, 1)
            stderr = buf_err.getvalue()
            stdout = buf_out.getvalue()
            self.assertIn("broken relative link 'references/missing.md'", stderr)
            self.assertNotIn("not-a-link.md", stderr)
            self.assertIn("Hardcoded ~/.claude/skills path", stderr)
            self.assertIn("Hardcoded /home/<user>/ absolute path", stderr)
            self.assertIn("Misplaced SKILL.md", stderr)
            self.assertIn("agents/openai.yaml", stdout)

    def test_validate_profile_duplicate_and_budget(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _make_repo(tmp)
            ext = tmp / "ext-repo"
            _write_skill(repo / "skills" / "vllm" / "dup-skill", "dup-skill")
            _write_skill(ext / "skills" / "dup-skill", "dup-skill")
            _write_skill(ext / "hist-dir", "aliased-skill")

            profile = repo / "profiles" / "dup.toml"
            profile.write_text(
                """[local]
layers = ["vllm"]
[[external]]
name = "ext"
root = "../ext-repo"
skills = [
  { path = "skills/dup-skill" },
  { path = "hist-dir", as = "aliased-skill" },
]
""",
                encoding="utf-8",
            )
            buf_out, buf_err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf_out), redirect_stderr(buf_err):
                rc = validate.validate_repo(repo, profile_path=profile)
            self.assertEqual(rc, 1)
            self.assertIn("Duplicate skill name 'dup-skill'", buf_err.getvalue())


class TestSyncLifecycle(unittest.TestCase):
    def test_sync_dry_run_create_update_prune_clean_and_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _make_repo(tmp)
            ext = tmp / "ext-skills"
            target = tmp / "agents-skills"

            _write_skill(repo / "skills" / "common" / "skill-a", "skill-a")
            _write_skill(repo / "skills" / "writing" / "skill-b", "skill-b")
            _write_skill(ext / "raw-folder", "ext-alias")

            profile = repo / "profiles" / "p.toml"
            profile.write_text(
                """[local]
layers = ["common", "writing"]
exclude = []
[[external]]
name = "ext"
root = "../ext-skills"
skills = [
  { path = "raw-folder", as = "ext-alias" }
]
[[external]]
name = "missing-opt"
root = "../does-not-exist"
optional = true
skills = [{ path = "x" }]
""",
                encoding="utf-8",
            )

            # 1. Dry-run creates nothing
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                rc = sync.sync_profile(profile, target, repo_root=repo, dry_run=True)
            self.assertEqual(rc, 0)
            self.assertFalse(target.exists())

            # 2. Pre-create an unmanaged user skill dir; sync must preserve it
            (target / "user-custom").mkdir(parents=True)

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = sync.sync_profile(profile, target, repo_root=repo)
            self.assertEqual(rc, 0)
            self.assertTrue((target / "skill-a").is_symlink())
            self.assertTrue((target / "skill-b").is_symlink())
            self.assertTrue((target / "ext-alias").is_symlink())
            self.assertEqual((target / "ext-alias").resolve(), (ext / "raw-folder").resolve())
            self.assertTrue((target / "user-custom").is_dir())

            # Status reports healthy (rc == 0)
            status_out = io.StringIO()
            with redirect_stdout(status_out):
                rc = sync.show_status(target)
            self.assertEqual(rc, 0)
            self.assertIn("[OK]", status_out.getvalue())
            self.assertIn("[UNMANAGED] user-custom", status_out.getvalue())

            # 3. Exclude skill-b -> pruned cleanly while user-custom untouched
            profile.write_text(
                """[local]
layers = ["common", "writing"]
exclude = ["skill-b"]
""",
                encoding="utf-8",
            )
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = sync.sync_profile(profile, target, repo_root=repo)
            self.assertEqual(rc, 0)
            self.assertTrue((target / "skill-a").is_symlink())
            self.assertFalse((target / "skill-b").exists() or (target / "skill-b").is_symlink())
            self.assertFalse((target / "ext-alias").exists() or (target / "ext-alias").is_symlink())
            self.assertTrue((target / "user-custom").is_dir())

            # 4. Real directory collision refuses even with --force
            _write_skill(repo / "skills" / "common" / "user-custom", "user-custom")
            err_buf = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err_buf):
                rc = sync.sync_profile(profile, target, repo_root=repo, force=True)
            self.assertEqual(rc, 1)
            self.assertIn("refusing to overwrite", err_buf.getvalue())

            # 5. Clean removes only managed symlinks, keeps user-custom
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = sync.clean_target(target)
            self.assertEqual(rc, 0)
            self.assertFalse((target / "skill-a").is_symlink())
            self.assertFalse((target / sync.MANIFEST_NAME).exists())
            self.assertTrue((target / "user-custom").is_dir())

    def test_sync_exclude_git_updates_and_cleans_info_exclude(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = _make_repo(tmp)
            _write_skill(repo / "skills" / "writing" / "mkdocs-admonitions", "mkdocs-admonitions")

            profile = repo / "profiles" / "notes.toml"
            profile.write_text('[local]\ninclude = ["writing/mkdocs-admonitions"]\n', encoding="utf-8")

            notes_repo = tmp / "notes-repo"
            notes_repo.mkdir()
            subprocess.run(["git", "init", "-q", str(notes_repo)], check=True)
            exclude_file = notes_repo / ".git" / "info" / "exclude"
            exclude_file.write_text("# user rule\n*.tmp\n", encoding="utf-8")

            target = notes_repo / ".agents" / "skills"
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = sync.sync_profile(profile, target, repo_root=repo, exclude_git=True)
            self.assertEqual(rc, 0)

            content = exclude_file.read_text(encoding="utf-8")
            self.assertIn("*.tmp", content)
            self.assertIn("/.agents/skills/mkdocs-admonitions", content)
            self.assertIn(f"/.agents/skills/{sync.MANIFEST_NAME}", content)

            # git status in notes_repo should remain completely clean!
            status = subprocess.check_output(
                ["git", "-C", str(notes_repo), "status", "--porcelain"], text=True
            ).strip()
            self.assertEqual(status, "")

            # Clean removes managed symlinks and managed exclude block while keeping user rule
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = sync.clean_target(target, exclude_git=True)
            self.assertEqual(rc, 0)
            cleaned = exclude_file.read_text(encoding="utf-8")
            self.assertIn("*.tmp", cleaned)
            self.assertNotIn("workflow-skills managed", cleaned)
            self.assertFalse(os.path.lexists(target / "mkdocs-admonitions"))


class TestSketchSvgFontDiscovery(unittest.TestCase):
    def test_find_default_wenkai_precedence(self) -> None:
        import importlib.util

        script_path = skill_lib.REPO_ROOT / "skills/writing/sketch-svg/scripts/prepare_fonts.py"
        spec = importlib.util.spec_from_file_location("prepare_fonts", script_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_skill = tmp / "ws/workflow-skills/skills/writing/sketch-svg"
            fake_skill.mkdir(parents=True)
            sibling_font = tmp / "ws/notes/assets/fonts/LXGWWenKaiGBScreen.ttf"
            sibling_font.parent.mkdir(parents=True)
            sibling_font.write_bytes(b"sibling")

            other_cwd = tmp / "other-project"
            other_cwd.mkdir()

            old_env = os.environ.pop(mod.WENKAI_ENV_VAR, None)
            try:
                # Falls back cleanly to sibling notes repo
                self.assertEqual(mod.find_default_wenkai(cwd=other_cwd, skill_dir=fake_skill), sibling_font.resolve())

                # Repo-local assets/fonts/ takes priority over sibling
                cwd_font = other_cwd / "assets/fonts/LXGWWenKaiGBScreen.ttf"
                cwd_font.parent.mkdir(parents=True)
                cwd_font.write_bytes(b"cwd")
                self.assertEqual(mod.find_default_wenkai(cwd=other_cwd, skill_dir=fake_skill), cwd_font.resolve())

                # Environment variable takes priority over repo-local
                env_font = tmp / "custom/LXGWWenKaiGBScreen.ttf"
                env_font.parent.mkdir(parents=True)
                env_font.write_bytes(b"env")
                os.environ[mod.WENKAI_ENV_VAR] = str(env_font)
                self.assertEqual(mod.find_default_wenkai(cwd=other_cwd, skill_dir=fake_skill), env_font.resolve())
            finally:
                if old_env is not None:
                    os.environ[mod.WENKAI_ENV_VAR] = old_env
                else:
                    os.environ.pop(mod.WENKAI_ENV_VAR, None)

    def test_bundled_svg_exemplars_are_valid(self) -> None:
        import xml.etree.ElementTree as ET

        examples_dir = skill_lib.REPO_ROOT / "skills/writing/sketch-svg/assets/examples"
        svgs = sorted(examples_dir.glob("*.svg"))
        self.assertEqual(len(svgs), 6)
        for svg in svgs:
            raw = svg.read_text(encoding="utf-8")
            tree = ET.fromstring(raw)
            self.assertIn("viewBox", tree.attrib, msg=str(svg))
            self.assertIn("Comic Shanns", raw, msg=str(svg))
            self.assertIn("WenKaiSketch", raw, msg=str(svg))
            self.assertIn("font-license", raw, msg=str(svg))
            tags = {el.tag.rsplit("}", 1)[-1] for el in tree}
            self.assertIn("title", tags, msg=str(svg))
            self.assertIn("desc", tags, msg=str(svg))

    def test_mkdocs_tech_note_audit_catches_pitfalls(self) -> None:
        import importlib.util

        script_path = skill_lib.REPO_ROOT / "skills/writing/mkdocs-tech-note/scripts/audit_note.py"
        spec = importlib.util.spec_from_file_location("audit_note", script_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bad_md = tmp / "bad.md"
            bad_md.write_text(
                "---\ntitle: Demo\ntags:\n  - 中文标签\n  - vLLM\n  - vllm\n---\n\n"
                "## 1. Formula $x^2$ in Heading\n\n"
                "1. Top\n   - Three-space bullet\n\n"
                "$$\\text{LUT\\_ONE} = 64$$\n",
                encoding="utf-8",
            )
            errs = mod.audit_markdown(bad_md)
            joined = "\n".join(errs)
            self.assertIn("Non-English tag", joined)
            self.assertIn("Duplicate tag", joined)
            self.assertIn("Heading contains '$'", joined)
            self.assertIn("3-space nested sub-bullet", joined)
            self.assertIn("MathJax v3 literal backslash", joined)

            good_md = tmp / "good.md"
            good_md.write_text(
                "---\ntitle: Clean Note\ntags:\n  - vLLM\n  - ROCm\n---\n\n"
                "## 1. Clean Heading\n\n"
                "1. Top\n    - Four-space bullet\n\n"
                "$$\\mathrm{LUT\\_ONE} = 64$$\n",
                encoding="utf-8",
            )
            self.assertEqual(mod.audit_markdown(good_md), [])

            tiring = tmp / "tiring.md"
            tiring.write_text(
                "---\ntitle: Demo\n---\n\n# Demo\n\n!!! abstract \"摘要\"\n\n    彻底解决！\n\n"
                "## 1. 背景\n\n正文。\n\n## 3.6 与 3.8 的差异\n\n正文。\n",
                encoding="utf-8",
            )
            notes = "\n".join(mod.style_notes(tiring))
            self.assertIn("opens with a box", notes)
            self.assertIn("1 numbered headings", notes)
            self.assertIn("hype words", notes)
            self.assertIn("exclamation marks", notes)
            self.assertEqual(mod.style_notes(good_md), ["1 numbered headings, e.g. ## 1. Clean Heading"])

            code = tmp / "code.md"
            code.write_text("正文讲瓦片。\n\n```python\n" + "x = 1\n" * 26 + "```\n\n```text\n" + "y\n" * 40 + "```\n", encoding="utf-8")
            notes = "\n".join(mod.style_notes(code))
            self.assertIn("literally translated terms: 瓦片", notes)
            self.assertIn("1 code blocks over 25 lines", notes)

    def test_check_sources_finds_bad_links_and_altered_excerpts(self) -> None:
        mod = load_script("skills/writing/mkdocs-tech-note/scripts/check_sources.py")
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
            (repo / "a.py").write_text("def f(\n    x: int,\n):\n    y = x + 1\n    return y * 2\n", encoding="utf-8")
            for cmd in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
                subprocess.run(git + cmd, check=True)
            sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            url = f"https://github.com/o/r/blob/{sha}/"
            note = Path(td) / "note.md"

            def check(text: str):
                note.write_text(text, encoding="utf-8")
                return mod.check_note(note, mod.Sources({"o/r": str(repo)}, Path(td)))

            good = f"## A\n[f]({url}a.py#L1-L5)\n\n```python\ndef f(x: int,):\n    # ...\n    y = x + 1  # 加一\n    return y * 2\n```\n"
            self.assertEqual(check(good), ([], [], 1, 1))
            _, warnings, _, excerpts = check(good.replace("y * 2", "y * 3"))
            self.assertEqual((len(warnings), excerpts), (1, 1))
            self.assertIn("return y * 3", warnings[0])
            errors = "\n".join(check(f"[a]({url}a.py#L4-L99) [b]({url}gone.py) [c](https://github.com/o/r/blob/main/a.py)\n")[0])
            self.assertIn("outside the file", errors)
            self.assertIn("no readable file gone.py", errors)
            self.assertIn("is not pinned", errors)


class TestCommonSkillTools(unittest.TestCase):
    def test_model_compute_simulation_rdna_gpu_and_gemma4(self) -> None:
        script = skill_lib.REPO_ROOT / "skills/common/model-compute-simulation/scripts/model_compute_simulator.py"
        res = subprocess.run(
            [
                sys.executable,
                str(script),
                "google/gemma-4-E4B-it",
                "--batch-size", "1",
                "--seq-len", "1",
                "--context-len", "2048",
                "--tp", "1",
                "--dp", "1",
                "--ep", "1",
                "--gpu", "890m",
                "--dtype", "bf16",
                "--measured-ms", "25.0",
                "--format", "json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        import json

        payload = json.loads(res.stdout)
        self.assertEqual(payload["gpu"], "890m")
        self.assertEqual(payload["tp"], 1)
        self.assertGreater(payload["mfu_pct"], 0.0)

    def test_model_architecture_diagram_gemma4_lookup(self) -> None:
        script = skill_lib.REPO_ROOT / "skills/common/model-architecture-diagram/scripts/model_architecture_diagram.py"
        res = subprocess.run(
            [sys.executable, str(script), "Gemma 4 E4B"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Gemma 4", res.stdout)
        self.assertIn("Source:", res.stdout)

    def test_perf_optimize_report_plot_perf_svg(self) -> None:
        import json
        import xml.etree.ElementTree as ET

        script = skill_lib.REPO_ROOT / "skills/common/perf-optimize-report/scripts/plot_perf.py"
        spec = {
            "title": "Gemma4-E4B Decode 吞吐（gfx1150）",
            "unit": "tok/s",
            "higher_is_better": True,
            "groups": ["BS=1", "BS=4"],
            "series": [
                {"name": "Baseline", "values": [28.0, 72.0]},
                {"name": "+ 优化 A", "values": [35.0, 90.0]},
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            spec_path = Path(td) / "spec.json"
            svg_path = Path(td) / "out.svg"
            spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            subprocess.run([sys.executable, str(script), str(spec_path), str(svg_path)], check=True)
            raw = svg_path.read_text(encoding="utf-8")
            ET.fromstring(raw)
            self.assertIn("+25.0%", raw)

    def test_perf_budget_finds_the_limit_and_ranks_by_possible_saving(self) -> None:
        mod = load_script("skills/common/inference-perf-tuning/scripts/perf_budget.py")
        result = mod.analyse({"bandwidth_gb_s": 200, "tflops": 50, "step_ms": 20, "segments": [
            {"name": "decode", "gb": 2.0, "gflop": 10, "ms": 11.0}, {"name": "lora", "gb": 0.1, "gflop": 0.1, "ms": 5.0},
            {"name": "prefill", "gb": 0.1, "gflop": 100, "ms": 2.5}]})
        rows = {r["name"]: r for r in result["rows"]}
        self.assertEqual([r["name"] for r in result["rows"]], ["lora", "decode", "prefill"])
        self.assertEqual((rows["decode"]["bound"], rows["prefill"]["bound"]), ("带宽", "算力"))
        self.assertAlmostEqual(rows["decode"]["mbu"], 10 / 11)
        self.assertAlmostEqual(rows["prefill"]["mfu"], 0.8)
        self.assertAlmostEqual(result["floor_ms"], 12.5)
        self.assertAlmostEqual(result["other_ms"], 1.5)
        mod.render(mod.analyse({"bandwidth_gb_s": 200, "tflops": 50, "segments": [{"name": "x", "gb": 1}]}))

    def test_ablation_alternates_order_and_separates_gain_from_noise(self) -> None:
        mod = load_script("skills/common/inference-perf-tuning/scripts/ablation.py")
        echo = "echo starting; echo '{\"ms\": '$MS', \"ctl\": 5}'"
        plan = {"metric": "ms", "control": "ctl", "rounds": 2, "variants": [
            {"name": "base", "cmd": echo, "env": {"MS": 100}}, {"name": "+A", "cmd": echo, "env": {"MS": 90}},
            {"name": "bad", "cmd": "exit 3"}]}
        with tempfile.TemporaryDirectory() as td, redirect_stderr(io.StringIO()):
            out = Path(td) / "runs.jsonl"
            self.assertEqual(mod.run(plan, out), 2)
            records = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["name"] for r in records], ["base", "+A", "bad", "bad", "+A", "base"])
        text = mod.report(plan, records)
        self.assertRegex(text, r"\| \+A .*-10\.0% .*变好")
        self.assertIn("失败：第 1 轮 bad", text)

        noisy = [{"round": i, "name": n, "metrics": {"ms": v, "ctl": c}} for i, (n, v, c) in enumerate(
            [("base", 100, 5), ("+A", 99, 5), ("base", 97, 5), ("+A", 98, 6)])]
        text = mod.report(plan, noisy)
        self.assertIn("在波动范围内", text)
        self.assertIn("对照漂移：第 4 轮 +A", text)

    def test_find_framework_skills_filters_by_first_sentence(self) -> None:
        mod = load_script("skills/common/inference-perf-tuning/scripts/find_framework_skills.py")
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            for path, desc in ((".agents/skills/micro", '"Time a GPU kernel. Use when slow."'),
                               ("pkg/.claude/skills/docs", ">\n  Write docs.\n  Not for kernels.")):
                (repo / path).mkdir(parents=True)
                name = path.split("/")[-1]
                (repo / path / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\nBody\n", encoding="utf-8")
            self.assertEqual(mod.skills(repo, None)[1][2], "Write docs. Not for kernels.")
            shown = io.StringIO()
            with redirect_stdout(shown):
                self.assertEqual(mod.main([str(repo)]), 0)
            self.assertIn("1 of 2 skills", shown.getvalue())
            self.assertIn(".agents/skills/micro/SKILL.md", shown.getvalue())

    def test_check_graph_trace_detects_lost_kernels(self) -> None:
        mod = load_script("skills/common/llm-torch-profiler-analysis/scripts/check_graph_trace.py")
        self.assertEqual(mod.complete_replays([144, 1240, 144, 1240, 1239]), 5)  # two graphs, both intact
        self.assertEqual(mod.complete_replays([0] * 44 + [8, 513, 944]), 0)
        self.assertEqual(mod.complete_replays([900] * 9 + [450]), 9)

    def test_isa_stats_ignores_comments_and_reads_metadata(self) -> None:
        mod = load_script("skills/rocm-rdna/rdna-kernel-analysis/scripts/kernel_probe.py")
        body = "f:\n  s_load_b64 s[0:1], s[2:3]{}\n  buffer_load_b128 v[0:3]\n.Lfunc_end0:\n; Occupancy: 5\n.vgpr_count: 288\n.vgpr_spill_count: 0\n"
        a, b = mod.isa_stats(body.format("")), mod.isa_stats(body.format("  ; note"))
        self.assertEqual(a, b)
        self.assertEqual((a["instructions"], a["vgpr"], a["waves_per_simd"], a["vgpr_spill"]), (2, 288, 5, 0))
        self.assertEqual(a["ops"], {"buffer_load_b128": 1})

    def test_capacity_planner_vllm_rdna_uma_log(self) -> None:
        import json

        script = skill_lib.REPO_ROOT / "skills/common/llm-serving-capacity-planner/scripts/capacity_analyzer.py"
        log_text = (
            "INFO 12-08 10:00:00 [model_runner.py:1] Model loading took 4.12 GiB and 3.5 seconds\n"
            "INFO 12-08 10:00:05 [gpu_worker.py:1] Free memory on device (18.50/24.00 GiB) on startup. "
            "Desired GPU memory utilization is (0.85, 20.40 GiB). Actual usage is 4.12 GiB for weight, "
            "0.60 GiB for peak activation, 0.15 GiB for non-torch memory, and 0.40 GiB for CUDAGraph memory. "
            "Replace gpu_memory_utilization config with `--kv-cache-memory=15130000000` to fit into requested memory.\n"
            "INFO 12-08 10:00:05 [gpu_worker.py:2] Available KV cache memory: 14.00 GiB\n"
            "INFO 12-08 10:00:06 [kv_cache_utils.py:1] GPU KV cache size: 131,072 tokens\n"
            "INFO 12-08 10:00:06 [kv_cache_utils.py:2] Maximum concurrency for 8,192 tokens per request: 16.00x\n"
        )
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "vllm.log"
            log_path.write_text(log_text, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(script), "--log-file", str(log_path), "--gpu", "gfx1150", "--format", "json"],
                capture_output=True,
                text=True,
                check=True,
            )
            payload = json.loads(res.stdout)
            self.assertEqual(payload["framework"], "vllm")
            self.assertEqual(payload["gpu"], "gfx1150")
            self.assertAlmostEqual(payload["memory_breakdown"]["model_weights_gib"], 4.12)
            self.assertAlmostEqual(payload["memory_breakdown"]["kv_pool_gib"], 14.0)


class TestFastFlowLMSkillTools(unittest.TestCase):
    def test_xdna2_budget_calc_l1_l2_roofline_and_tops(self) -> None:
        import json

        script = skill_lib.REPO_ROOT / "skills/fastflowlm/xdna2-kernel-design/scripts/xdna2_budget_calc.py"
        # L1 GEMM: 144x72x144 int8 single-buffered C = 60.75 KiB <= 63 KiB
        res_l1 = subprocess.run(
            [sys.executable, str(script), "--json", "l1-gemm", "--m", "144", "--k", "72", "--n", "144"],
            capture_output=True, text=True, check=True,
        )
        p1 = json.loads(res_l1.stdout)
        self.assertTrue(p1["fits_l1"])
        self.assertAlmostEqual(p1["kib"]["total"], 60.75)

        # L1 GEMM with fractional block/sub-byte dtypes: bfp16ebs8 (1.125 B) and q4_1 (0.625 B)
        res_bfp = subprocess.run(
            [
                sys.executable, str(script), "--json", "l1-gemm",
                "--m", "64", "--k", "64", "--n", "64",
                "--ty-a", "bfp16ebs8", "--ty-b", "q4_1", "--ty-c", "bf16",
            ],
            capture_output=True, text=True, check=True,
        )
        p_bfp = json.loads(res_bfp.stdout)
        self.assertTrue(p_bfp["fits_l1"])
        self.assertEqual(p_bfp["bytes"]["A"], 2 * 64 * 64 * 9 // 8)
        self.assertEqual(p_bfp["bytes"]["B"], 2 * 64 * 64 * 5 // 8)

        # L2 KV: DH=512, lk_mt=128 ping-pong fills full 512 KiB (no Q/O headroom)
        res_l2 = subprocess.run(
            [sys.executable, str(script), "--json", "l2-kv", "--lk-mt", "128", "--head-dim", "512", "--dtype-bytes", "bf16", "--pingpong"],
            capture_output=True, text=True, check=True,
        )
        p2 = json.loads(res_l2.stdout)
        self.assertFalse(p2["fits_with_qo_headroom"])
        self.assertAlmostEqual(p2["kib"]["total_kv"], 512.0)

        # Roofline (GEMM peak, 8 B/clk per channel): 50 Ops/B on L2 is memory-bound vs ridge 85.3
        res_rf_gemm = subprocess.run(
            [
                sys.executable, str(script), "--json", "roofline",
                "--workload", "gemm-bfp16", "--flops", "50000", "--bytes-l2", "1000", "--arch", "xdna2",
            ],
            capture_output=True, text=True, check=True,
        )
        p3_gemm = json.loads(res_rf_gemm.stdout)
        self.assertAlmostEqual(p3_gemm["levels"]["l2"]["ridge_ops_per_byte"], 85.3)
        self.assertEqual(p3_gemm["primary_bottleneck"], "l2_bandwidth_bound")

        # Roofline (FlashAttention ceiling 202 FLOP/clk at 8 B/clk): L2=16.8; OI_L2=16 -> l2_bandwidth_bound
        res_rf_fa = subprocess.run(
            [
                sys.executable, str(script), "--json", "roofline",
                "--workload", "flashattention", "--flops", "16000", "--bytes-l2", "1000", "--arch", "xdna2",
            ],
            capture_output=True, text=True, check=True,
        )
        p3_fa = json.loads(res_rf_fa.stdout)
        self.assertAlmostEqual(p3_fa["levels"]["l2"]["ridge_ops_per_byte"], 16.8)
        self.assertEqual(p3_fa["primary_bottleneck"], "l2_bandwidth_bound")

        # TOPS: 8 cols full npu4 DPM 0..7 table (8 entries; DPM 7 @ 1800 MHz -> 58.98 exact, 58 driver int)
        res_tp = subprocess.run(
            [sys.executable, str(script), "--json", "tops", "--cols", "8"],
            capture_output=True, text=True, check=True,
        )
        p4 = json.loads(res_tp.stdout)
        self.assertEqual(len(p4["points"]), 8)
        self.assertEqual(p4["points"][5]["dpm"], 5)
        self.assertEqual(p4["points"][5]["hclk_mhz"], 1408)
        self.assertEqual(p4["points"][7]["dpm"], 7)
        self.assertAlmostEqual(p4["points"][7]["tops"], 58.98)
        self.assertEqual(p4["points"][7]["driver_int_tops"], 58)

    def test_flm_devkit_precheck_catches_commented_symbolic_manual_bin_and_notice(self) -> None:
        import json

        script = skill_lib.REPO_ROOT / "skills/fastflowlm/flm-devkit-workflow/scripts/flm_devkit_precheck.py"
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "flm"
            (fake / "flm-dev-kit/FLM_DLL/detail/demo_npu").mkdir(parents=True)
            (fake / "flm-dev-kit/FLM_DLL/detail/q4nx").mkdir(parents=True)
            (fake / "src/xclbins/DEMO").mkdir(parents=True)
            subprocess.run(["git", "init", "-q", str(fake)], check=True)
            subprocess.run(["git", "-C", str(fake), "config", "user.email", "t@example.com"], check=True)
            subprocess.run(["git", "-C", str(fake), "config", "user.name", "T"], check=True)

            # Good Makefiles first -> initial commit
            mk = fake / "flm-dev-kit/FLM_DLL/detail/demo_npu/Makefile"
            mk.write_text("TARGET = libdemo_npu.so\nLIB_FLAGS += -Wl,-Bsymbolic-functions\n", encoding="utf-8")
            mk_q4 = fake / "flm-dev-kit/FLM_DLL/detail/q4nx/Makefile"
            mk_q4.write_text("TARGET = libq4nx.so\nLIB_FLAGS += -Wl,-Bsymbolic-functions\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(fake), "add", "."], check=True)
            subprocess.run(["git", "-C", str(fake), "commit", "-q", "-m", "init"], check=True)

            ok_res = subprocess.run(
                [sys.executable, str(script), "--repo", str(fake), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok_res.returncode, 0, msg=ok_res.stdout + ok_res.stderr)

            # Break: comment out -Wl,-Bsymbolic-functions (must still fail!), remove it in q4nx,
            # stage manual src/xclbins edit, and add a new source file missing copyright notice
            mk.write_text("TARGET = libdemo_npu.so\n# LIB_FLAGS += -Wl,-Bsymbolic-functions\n", encoding="utf-8")
            mk_q4.write_text("TARGET = libq4nx.so\n", encoding="utf-8")
            (fake / "src/xclbins/DEMO/layer.xclbin").write_bytes(b"fake")
            new_src = fake / "flm-dev-kit/FLM_DLL/detail/demo_npu/helper.cpp"
            new_src.write_text("int f() { return 1; }\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(fake), "add", "src/xclbins/DEMO/layer.xclbin", str(new_src)], check=True)

            bad_res = subprocess.run(
                [sys.executable, str(script), "--repo", str(fake), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(bad_res.returncode, 1)
            payload = json.loads(bad_res.stdout)
            joined_err = "\n".join(payload["errors"])
            joined_warn = "\n".join(payload["warnings"])
            self.assertIn("demo_npu/Makefile", joined_err)
            self.assertIn("q4nx/Makefile", joined_err)
            self.assertIn("src/xclbins/DEMO/layer.xclbin", joined_err)
            self.assertIn("版权/SPDX", joined_warn)

    def test_xrt_smi_profile_parses_real_examine_table_and_decode_bw(self) -> None:
        import json

        script = skill_lib.REPO_ROOT / "skills/fastflowlm/flm-npu-debugging-and-profiling/scripts/xrt_smi_profile.py"
        # Exact format from live `xrt-smi examine -r all` on Ryzen AI 9 HX 370 (XRT 2.25)
        sample_smi = (
            "XRT\n"
            "  Version              : 2.25.37\n"
            "  amdxdna Version      : 2.25.260102.56.release_20260630, deadbeef\n"
            "  NPU Firmware Version : 1.1.2.64\n\n"
            "Device(s) Present\n"
            "|BDF             |Name       |Architecture  |Topology  |\n"
            "|----------------|-----------|--------------|----------|\n"
            "|[0000:c7:00.1]  |NPU Strix  |aie2p         |6x8       |\n\n"
            "Platform\n"
            "  Name                   : NPU Strix \n"
            "  Power Mode             : default \n"
            "  Total Columns          : 8 \n"
        )
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "smi.txt"
            f.write_text(sample_smi, encoding="utf-8")
            res = subprocess.run(
                [
                    sys.executable, str(script),
                    "--xrt-smi-file", str(f),
                    "--weights-gb", "4.0",
                    "--measured-tps", "10.0",
                    "--ddr-bw-gbs", "50.0",
                    "--json",
                ],
                capture_output=True, text=True, check=True,
            )
            payload = json.loads(res.stdout)
            parsed = payload["parsed_xrt_smi"]
            self.assertEqual(parsed["bdf"], "0000:c7:00.1")
            self.assertEqual(parsed["architecture"], "aie2p")
            self.assertEqual(parsed["topology"], "6x8")
            self.assertEqual(parsed["power_mode"], "default")
            self.assertEqual(parsed["firmware_version"], "1.1.2.64")
            self.assertEqual(payload["clock"]["cols"], 8)
            self.assertEqual(payload["clock"]["turbo_driver_int_tops"], 58)
            self.assertAlmostEqual(payload["decode_bandwidth"]["achieved_bw_gbs"], 40.0)
            self.assertGreaterEqual(payload["decode_bandwidth"]["ddr_bw_utilization"], 0.75)
            # Default power mode without HCLK should emit an actionable pmode hint
            self.assertTrue(any("--pmode" in msg for msg in payload["findings"]))


class TestPrDeepDiveNoteTools(unittest.TestCase):
    def _load_mod(self):
        import importlib.util

        script = skill_lib.REPO_ROOT / "skills/writing/pr-deep-dive-note/scripts/fetch_pr_note_data.py"
        spec = importlib.util.spec_from_file_location("fetch_pr_note_data", script)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_parse_pr_ref_variants_and_truncation(self) -> None:
        mod = self._load_mod()
        self.assertEqual(
            mod.parse_pr_ref("https://github.com/vllm-project/vllm/pull/35963/files"),
            ("vllm-project/vllm", 35963),
        )
        self.assertEqual(mod.parse_pr_ref("ROCm/vllm#1234"), ("ROCm/vllm", 1234))
        self.assertEqual(mod.parse_pr_ref("#42", default_repo="FastFlowLM/FastFlowLM"), ("FastFlowLM/FastFlowLM", 42))
        self.assertEqual(mod.parse_pr_ref("99"), ("vllm-project/vllm", 99))
        with self.assertRaises(ValueError):
            mod.parse_pr_ref("not-a-pr-ref")

        sample_diff = "line1\nline2\nline3\n"
        self.assertEqual(mod.truncate_diff(sample_diff, max_chars=100), sample_diff)
        truncated = mod.truncate_diff(sample_diff, max_chars=12)
        self.assertIn("line1\nline2\n", truncated)
        self.assertIn("diff truncated", truncated)

        summary = mod.summarize_pr_payload(
            {
                "repo": "vllm-project/vllm",
                "pr": {"number": 35963, "title": "ViT Full CUDA Graph", "state": "MERGED", "additions": 100, "deletions": 5},
                "files": [{"filename": "a.py"}],
                "issue_comments": [{"id": 1}],
                "review_comments": [{"id": 2}, {"id": 3}],
            }
        )
        self.assertIn("vllm-project/vllm#35963", summary)
        self.assertIn("1 files, 3 comments", summary)

    def test_audit_svg_rejects_wordy_mechanism_svg_and_passes_exemplars(self) -> None:
        import importlib.util

        script = skill_lib.REPO_ROOT / "skills/writing/mkdocs-tech-note/scripts/audit_note.py"
        spec = importlib.util.spec_from_file_location("audit_note", script)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # All bundled sketch-svg exemplars must stay within the visible-character limits
        for svg in sorted((skill_lib.REPO_ROOT / "skills/writing/sketch-svg/assets/examples").glob("*.svg")):
            errs = [e for e in mod.audit_svg(svg) if "Text-heavy" in e or "prose-like" in e]
            self.assertEqual(errs, [], msg=f"{svg.name}: {errs}")

        # A synthetic wordy "boxed PPT" mechanism SVG must be flagged
        wordy_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="460" viewBox="0 0 1000 460">\n'
            '<title>Wordy</title><desc>Wordy</desc><metadata id="font-license">MIT</metadata>\n'
            '<defs><style>@font-face{font-family:"Comic Shanns";}@font-face{font-family:"WenKaiSketch";}</style></defs>\n'
            '<text x="40" y="60" font-size="14">因为每次调用都会产生大量主机侧发射开销，所以我们必须先捕获完整图。</text>\n'
            '<text x="40" y="120" font-size="14">通过贪心装箱实现不同分辨率图片的自动合批并减少多余计算浪费。</text>\n'
            '<text x="40" y="180" font-size="14">因此推理热路径只需要原地拷贝数据到固定缓冲即可直接回放完成。</text>\n'
            '<text x="40" y="240" font-size="14">如果输入超过最大预算阈值，那么系统会自动退回到常规动态执行分支，避免出现越界异常和静默错误。</text>\n'
            '<text x="40" y="300" font-size="14">此外在多卡数据并行模式下，各个工作进程独立处理分片后再经集合通信汇总全部输出张量。</text>\n'
            '<text x="40" y="360" font-size="14">最终可以在不牺牲精度的前提下显著缩短视觉编码阶段延迟并提升整机吞吐能力。</text>\n'
            '</svg>\n'
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "wordy.svg"
            p.write_text(wordy_svg, encoding="utf-8")
            errs = mod.audit_svg(p)
            joined = "\n".join(errs)
            self.assertIn("Text-heavy mechanism SVG", joined)
            self.assertIn("prose-like sentences", joined)

            # The same text passes the character limit as a whole-network figure, and height is capped.
            labels = "".join(f'<text x="40" y="{40 + i * 20}" font-size="14">{"GQA RMSNorm" * 2}</text>' for i in range(12))
            svg = wordy_svg[: wordy_svg.index("<text")] + labels + "</svg>"
            for stem, too_many in (("plain", True), ("demo-network", False), ("demo-poster", False)):
                q = Path(td) / f"{stem}.svg"
                q.write_text(svg, encoding="utf-8")
                self.assertEqual("Text-heavy" in "\n".join(mod.audit_svg(q)), too_many, msg=stem)
            tall = Path(td) / "tall-network.svg"
            tall.write_text(svg.replace("0 0 1000 460", "0 0 1000 1300"), encoding="utf-8")
            self.assertIn("1300 tall", "\n".join(mod.audit_svg(tall)))


if __name__ == "__main__":
    unittest.main()
