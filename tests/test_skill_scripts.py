#!/usr/bin/env python3
"""Fast (<1s) regression & contract tests for process-task skill scripts and docs."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def run_tool(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


class TestProcessTaskSkill(unittest.TestCase):
    def test_skill_md_fits_single_read_and_links_valid(self):
        skill_md = SKILL_ROOT / "SKILL.md"
        size = skill_md.stat().st_size
        self.assertLess(size, 46080, f"SKILL.md ({size}B) exceeds 46,080B single read_file limit")

        text = skill_md.read_text(encoding="utf-8")
        for link in re.findall(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)\s]+)?\)", text):
            if link.startswith(("http://", "https://", "file://", "mailto:")):
                continue
            target = (SKILL_ROOT / link).resolve()
            self.assertTrue(target.exists(), f"Broken link in SKILL.md: {link}")

    def test_no_orphan_files_in_skill(self):
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        ignored_prefixes = ("tests/",)
        ignored_exact = {"SKILL.md", "README.md", "skill.json", ".gitignore", "scripts/README.md", "resources/README.md"}
        for root, dirs, files in os.walk(SKILL_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for fn in files:
                rel = os.path.relpath(os.path.join(root, fn), SKILL_ROOT)
                if rel in ignored_exact or rel.startswith(ignored_prefixes) or rel.startswith("resources/data/edge_cases/"):
                    continue
                base = os.path.basename(rel)
                self.assertTrue(
                    rel in skill_md or base in skill_md,
                    f"Orphan file not referenced in SKILL.md: {rel}",
                )

    def test_scaffold_standard_epic_and_et_only(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_scaffold_") as tmp:
            script = str(SKILL_ROOT / "scripts" / "governance" / "scaffold_task.sh")
            r_std = run_tool(["bash", script, f"{tmp}/STD-1"])
            self.assertEqual(r_std.returncode, 0, r_std.stderr)
            for fn in ("01_requirement.md", "02_analysis_and_estimation.md", "03_verification_and_handover.md"):
                self.assertTrue((Path(tmp) / "STD-1" / fn).exists())

            r_et = run_tool(["bash", script, f"{tmp}/ET-1", "--et-only"])
            self.assertEqual(r_et.returncode, 0, r_et.stderr)
            self.assertTrue((Path(tmp) / "ET-1" / "01_requirement.md").exists())
            self.assertTrue((Path(tmp) / "ET-1" / "02_analysis_and_estimation.md").exists())
            self.assertFalse((Path(tmp) / "ET-1" / "03_verification_and_handover.md").exists())

            r_epic = run_tool(["bash", script, f"{tmp}/EPIC-1", "--epic"])
            self.assertEqual(r_epic.returncode, 0, r_epic.stderr)
            self.assertTrue((Path(tmp) / "EPIC-1" / "subtasks").is_dir())

    def test_audit_task_health_formats_and_hygiene(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_health_") as tmp:
            tdir = Path(tmp) / "TASK-1"
            (tdir / "evidence" / "screenshots").mkdir(parents=True)
            (tdir / "evidence" / "screenshots" / "r1_ac1.png").write_bytes(b"png")

            (tdir / "01_requirement.md").write_text("# [TASK-1] Sample\n- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "03_verification_and_handover.md").write_text(
                "# Verification\n"
                "- **Overall Verdict**: VERDICT: READY / PASS (2/2 PASS)\n\n"
                "## 3. Living Matrix\n"
                "- [x] **AC 1 [Valid bullet / slash]**: PASS\n"
                "  - *Evidence*: [r1_ac1.png](evidence/screenshots/r1_ac1.png)\n"
                "| **BA 1** | Table row | **PASS** | [r1_ac1.png](evidence/screenshots/r1_ac1.png) |\n",
                encoding="utf-8",
            )
            audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")
            res = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["readiness"], "READY_FOR_HANDOVER")
            self.assertEqual(data["status_01"], "COMPLETED")
            self.assertEqual(data["total_criteria"], 2)

            (tdir / "draft_comment.md").write_text("bad", encoding="utf-8")
            res_bad = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(res_bad.returncode, 0)
            self.assertEqual(json.loads(res_bad.stdout)["readiness"], "GAPS_DETECTED")

    def test_lint_handover_pass_and_failures(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_handover_") as tmp:
            tdir = Path(tmp) / "TASK-2"
            (tdir / "evidence" / "changelog").mkdir(parents=True)
            (tdir / "03_verification_and_handover.md").write_text(
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option B: Final QA & Client Handover Comment\n"
                "Hi @QA,\n\n"
                "- Scenario 1: Open https://example.com/products/shirt-01 and click Add to Bag.\n"
                "- Expected: Cart drawer opens showing 1 item.\n\n"
                "## 6. Project Memory & Closure Checklist\n"
                "- [x] Done\n",
                encoding="utf-8",
            )
            linter = str(SKILL_ROOT / "scripts" / "governance" / "lint_handover.py")
            res_ok = run_tool([sys.executable, linter, str(tdir), "--json"])
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
            self.assertEqual(json.loads(res_ok.stdout)["verdict"], "PASS")

            bad_file = tdir / "evidence" / "changelog" / "bad.md"
            bad_file.write_text("🚀 Tested on any product, ran yarn type-check, open console!", encoding="utf-8")
            res_bad = run_tool([sys.executable, linter, str(bad_file), "--json"])
            self.assertNotEqual(res_bad.returncode, 0)
            fails = [i["rule"] for i in json.loads(res_bad.stdout)["fails"]]
            self.assertIn("ZERO_EMOJI_RULE", fails)
            self.assertIn("NO_INTERNAL_JARGON", fails)
            self.assertIn("SPECIFIC_LINKS_MANDATE", fails)
            self.assertIn("NON_TECHNICAL_QA_STEPS", fails)

    def test_lint_template_syntax_liquid(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_syntax_") as tmp:
            good_liq = Path(tmp) / "good.liquid"
            good_liq.write_text("{% if product.available %}<p>{{ product.title }}</p>{% endif %}\n", encoding="utf-8")
            bad_liq = Path(tmp) / "bad.liquid"
            bad_liq.write_text("{% if product.available %}<p>hi</p>{% end if %}\n", encoding="utf-8")

            linter = str(SKILL_ROOT / "scripts" / "syntax" / "lint_template_syntax.py")
            self.assertEqual(run_tool([sys.executable, linter, str(good_liq)]).returncode, 0)
            self.assertNotEqual(run_tool([sys.executable, linter, str(bad_liq)]).returncode, 0)

    def test_pt_orchestrator_init_and_handover(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_cli_") as tmp:
            pt = str(SKILL_ROOT / "scripts" / "pt.py")
            res_init = run_tool([sys.executable, pt, "init", "DEMO-1", "--repo", tmp, "--et-only", "--json"])
            self.assertEqual(res_init.returncode, 0, res_init.stderr)
            payload = json.loads(res_init.stdout)
            self.assertEqual(payload["mode"], "et-only")
            tdir = Path(tmp) / "tasks" / "DEMO-1"
            self.assertTrue((tdir / "01_requirement.md").exists())
            self.assertFalse((tdir / "03_verification_and_handover.md").exists())

            (tdir / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS (1/1 PASS)\n"
                "- [x] **AC 1**: PASS\n\n"
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option B: Final QA & Client Handover Comment\n"
                "Hi @QA,\n\n"
                "- Scenario 1: Visit https://example.com/cart and add item SKU-1.\n\n"
                "## 6. Closure\n",
                encoding="utf-8",
            )
            res_ho = run_tool([sys.executable, pt, "handover", str(tdir)])
            self.assertEqual(res_ho.returncode, 0, res_ho.stdout + res_ho.stderr)
            self.assertTrue((tdir / "evidence" / "changelog" / "handover.md").exists())


if __name__ == "__main__":
    unittest.main()
