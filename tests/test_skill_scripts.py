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


def resolve_bash():
    if os.name == "nt":
        for root in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
            if root:
                for sub in (("Git", "bin", "bash.exe"), ("Git", "usr", "bin", "bash.exe")):
                    cand = os.path.join(root, *sub)
                    if os.path.isfile(cand):
                        return cand
    return shutil.which("bash") or "bash"


def run_tool(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True)


class TestProcessTaskSkill(unittest.TestCase):
    def test_skill_md_fits_single_read_and_links_valid(self):
        skill_md = SKILL_ROOT / "SKILL.md"
        size = skill_md.stat().st_size
        self.assertLess(size, 15500, f"SKILL.md ({size}B) should stay compact (<15.5KB)")

        text = skill_md.read_text(encoding="utf-8")
        for link in re.findall(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)\s]+)?\)", text):
            if link.startswith(("http://", "https://", "file://", "mailto:")):
                continue
            target = (SKILL_ROOT / link).resolve()
            self.assertTrue(target.exists(), f"Broken link in SKILL.md: {link}")

    def test_no_orphan_files_in_skill(self):
        catalog_text = "\n".join(
            (SKILL_ROOT / p).read_text(encoding="utf-8")
            for p in ("SKILL.md", "scripts/README.md", "resources/README.md")
        )
        ignored_prefixes = ("tests/",)
        ignored_exact = {"SKILL.md", "README.md", "skill.json", ".gitignore", ".gitattributes", "scripts/README.md", "resources/README.md", "config/local.json"}
        for root, dirs, files in os.walk(SKILL_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for fn in files:
                rel = os.path.relpath(os.path.join(root, fn), SKILL_ROOT)
                if rel in ignored_exact or rel.startswith(ignored_prefixes) or rel.startswith("resources/data/edge_cases/"):
                    continue
                base = os.path.basename(rel)
                self.assertTrue(
                    rel in catalog_text or base in catalog_text,
                    f"Orphan file not referenced in SKILL.md or catalog READMEs: {rel}",
                )

    def test_scaffold_standard_epic_and_et_only(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_scaffold_") as tmp:
            script = str(SKILL_ROOT / "scripts" / "governance" / "scaffold_task.sh")
            r_std = run_tool([resolve_bash(), script, f"{tmp}/STD-1"])
            self.assertEqual(r_std.returncode, 0, r_std.stderr)
            for fn in ("01_requirement.md", "02_analysis_and_estimation.md"):
                self.assertTrue((Path(tmp) / "STD-1" / fn).exists())
            self.assertFalse((Path(tmp) / "STD-1" / "03_verification_and_handover.md").exists())
            self.assertTrue((Path(tmp) / "STD-1" / "evidence" / ".probes").is_dir())
            self.assertFalse((Path(tmp) / "STD-1" / "evidence" / "attempts").exists())

            r_std_03 = run_tool([resolve_bash(), script, f"{tmp}/STD-1", "--with-03"])
            self.assertEqual(r_std_03.returncode, 0, r_std_03.stderr)
            self.assertTrue((Path(tmp) / "STD-1" / "03_verification_and_handover.md").exists())

            r_et = run_tool([resolve_bash(), script, f"{tmp}/ET-1", "--et-only", "--with-03"])
            self.assertEqual(r_et.returncode, 0, r_et.stderr)
            self.assertTrue((Path(tmp) / "ET-1" / "01_requirement.md").exists())
            self.assertTrue((Path(tmp) / "ET-1" / "02_analysis_and_estimation.md").exists())
            self.assertFalse((Path(tmp) / "ET-1" / "03_verification_and_handover.md").exists())

            r_epic = run_tool([resolve_bash(), script, f"{tmp}/EPIC-1", "--epic"])
            self.assertEqual(r_epic.returncode, 0, r_epic.stderr)
            self.assertTrue((Path(tmp) / "EPIC-1" / "subtasks").is_dir())
            self.assertFalse((Path(tmp) / "EPIC-1" / "03_verification_and_handover.md").exists())

            r_epic_03 = run_tool([resolve_bash(), script, f"{tmp}/EPIC-1", "--epic", "--with-03"])
            self.assertEqual(r_epic_03.returncode, 0, r_epic_03.stderr)
            self.assertIn("(Epic Aggregated)", (Path(tmp) / "EPIC-1" / "03_verification_and_handover.md").read_text(encoding="utf-8"))

    def test_audit_task_health_formats_and_hygiene(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_health_") as tmp:
            tdir = Path(tmp) / "TASK-1"
            (tdir / "evidence" / "screenshots").mkdir(parents=True)
            (tdir / "evidence" / ".probes").mkdir(parents=True)
            (tdir / "evidence" / "screenshots" / "r1_ac1.png").write_bytes(b"png")
            (tdir / "evidence" / ".probes" / "ui_audit_r1_ac1.json").write_text('{"overall":"PASS"}', encoding="utf-8")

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
            good_liq.write_text('{% if product.available and product.title contains "(Sale)" %}<p>{{ product.title }}</p>{% endif %}\n', encoding="utf-8")
            bad_liq = Path(tmp) / "bad.liquid"
            bad_liq.write_text("{% if (a == 1 or b == 2) %}<p>hi</p>{% end if %}\n", encoding="utf-8")
            good_hbs = Path(tmp) / "good.html"
            good_hbs.write_text("{{# if currency}}<p>AUD</p>{{/if}}\n", encoding="utf-8")

            linter = str(SKILL_ROOT / "scripts" / "syntax" / "lint_template_syntax.py")
            self.assertEqual(run_tool([sys.executable, linter, str(good_liq)]).returncode, 0)
            self.assertEqual(run_tool([sys.executable, linter, str(good_hbs)]).returncode, 0)
            res_bad = run_tool([sys.executable, linter, str(bad_liq)])
            self.assertNotEqual(res_bad.returncode, 0)
            self.assertIn("LIQUID_GROUPING_PARENS", res_bad.stdout)

    def test_pt_orchestrator_init_and_handover(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_cli_") as tmp:
            pt = str(SKILL_ROOT / "scripts" / "pt.py")
            env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}
            res_init = subprocess.run([sys.executable, pt, "init", "DEMO-1", "--repo", tmp, "--et-only", "--json"], env=env, text=True, capture_output=True)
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
            res_ho = subprocess.run([sys.executable, pt, "handover", str(tdir)], env=env, text=True, capture_output=True)
            self.assertEqual(res_ho.returncode, 0, res_ho.stdout + res_ho.stderr)
            self.assertTrue((tdir / "evidence" / "changelog" / "handover.md").exists())

            # QA-only client profile (configured via PT_QA_ONLY_MARKERS / config/local.json): skip Option A handover.md, emit/lint qa_handover.md only
            qa_only_env = {**env, "PT_QA_ONLY_MARKERS": "[ClientQAOnly]"}
            mr_dir = Path(tmp) / "tasks" / "PROJ-999"
            (mr_dir / "evidence" / "changelog").mkdir(parents=True)
            (mr_dir / "00_clickup_ticket.md").write_text("# [PROJ-999] [ClientQAOnly] Sample QA-Only Task\n", encoding="utf-8")
            (mr_dir / "01_requirement.md").write_text("- **Status**: PRE-CHECK PASS (AWAITING DEPLOY)\n", encoding="utf-8")
            (mr_dir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY\n"
                "- [x] **AC 1**: PASS\n\n"
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option A: PR / Tech Lead Handoff Block\n"
                "- **PR Title**: `[PROJ-999] Test`\n",
                encoding="utf-8",
            )
            (mr_dir / "evidence" / "changelog" / "qa_handover.md").write_text(
                "Hi QA,\n\nReady once staging deploys.\n\n- Scenario 1: Checkout opt-in\n  - Link: https://staging.example.com/\n  - Step: Place guest order.\n  - Expected: Syncs to CRM.\n",
                encoding="utf-8",
            )
            res_mr = subprocess.run([sys.executable, pt, "handover", str(mr_dir)], env=qa_only_env, text=True, capture_output=True)
            self.assertEqual(res_mr.returncode, 0, res_mr.stdout + res_mr.stderr)
            self.assertFalse((mr_dir / "evidence" / "changelog" / "handover.md").exists())
            self.assertTrue((mr_dir / "evidence" / "changelog" / "qa_handover.md").exists())

    def test_audit_task_health_brain_leak_and_machine_receipts(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_brain_") as tmp:
            tdir = Path(tmp) / "DEMO-2"
            (tdir / "evidence" / "screenshots").mkdir(parents=True)
            (tdir / "evidence" / "probes").mkdir(parents=True)
            (tdir / "evidence" / "screenshots" / "r1_ac1_375.png").write_bytes(b"png")
            (tdir / "evidence" / "probes" / "ui_audit_r1_ac1.json").write_text('{"overall":"PASS"}', encoding="utf-8")
            (tdir / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS\n"
                "- [x] **AC 1**: PASS ([shot](evidence/screenshots/r1_ac1_375.png))\n"
                "```text\n/.gemini/antigravity/brain/ignored-in-codeblock\n```\n",
                encoding="utf-8",
            )
            audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")
            res_ok = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout)

            # Inject brain/ leak link in 03 -> must FAIL
            with open(tdir / "03_verification_and_handover.md", "a", encoding="utf-8") as f:
                f.write("- Bad: [img](file:///home/user/.gemini/antigravity/brain/xyz/.user_uploaded/a.png)\n")
            res_leak = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(res_leak.returncode, 0)
            gaps = "\n".join(json.loads(res_leak.stdout)["gaps"])
            self.assertIn("Brain-path leak", gaps)
            self.assertIn("evidence/user_inputs/", gaps)

    def test_audit_blast_radius_multirepo_prefix_and_sec123(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_blast_") as tmp:
            ws = Path(tmp) / "store-ws"
            sub = ws / "theme-subrepo"
            tdir = ws / "tasks" / "AQ-999"
            (sub / "src").mkdir(parents=True)
            tdir.mkdir(parents=True)

            run_tool(["git", "init", "-b", "master"], cwd=str(sub))
            run_tool(["git", "config", "user.email", "dev@example.com"], cwd=str(sub))
            run_tool(["git", "config", "user.name", "Dev"], cwd=str(sub))
            (sub / "src" / "app.scss").write_text("body{}\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(sub))
            run_tool(["git", "commit", "-m", "init"], cwd=str(sub))
            # Second commit on master from a previous unrelated task (must NOT leak via HEAD~1 fallback)
            (sub / "src" / "prev_task.scss").write_text("p{}\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(sub))
            run_tool(["git", "commit", "-m", "prev task on master"], cwd=str(sub))
            run_tool(["git", "checkout", "-b", "AQ-999"], cwd=str(sub))
            (sub / "src" / "app.scss").write_text("body{color:red;}\n", encoding="utf-8")

            # Declare subrepo-prefixed path in Section 2 (not Section 3)
            (tdir / "02_analysis_and_estimation.md").write_text(
                "## 1. Requirement Analysis\n"
                "- **Affected Files**: `theme-subrepo/src/app.scss`\n\n"
                "## 2. Expected File Changes\n"
                "- **`theme-subrepo/src/app.scss`**:\n"
                "  - Update color.\n\n"
                "## 3. Solution & Technical Approach\n"
                "- Updated stylesheet.\n",
                encoding="utf-8",
            )
            br = str(SKILL_ROOT / "scripts" / "security" / "audit_blast_radius.py")
            res = run_tool([sys.executable, br, str(tdir), str(sub)])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_pt_multirepo_auto_resolve_and_archive_restore(self):
        with tempfile.TemporaryDirectory(prefix="pt_test_multi_") as tmp:
            ws = Path(tmp) / "multi-ws"
            sub = ws / "shop-theme"
            arch = Path(tmp) / "archive"
            (sub / "snippets").mkdir(parents=True)
            run_tool(["git", "init", "-b", "main"], cwd=str(sub))
            run_tool(["git", "config", "user.email", "dev@example.com"], cwd=str(sub))
            run_tool(["git", "config", "user.name", "Dev"], cwd=str(sub))
            (sub / "snippets" / "box.liquid").write_text("{% if true %}hi{% endif %}\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(sub))
            run_tool(["git", "commit", "-m", "init"], cwd=str(sub))
            run_tool(["git", "checkout", "-b", "TASK-77"], cwd=str(sub))

            pt = str(SKILL_ROOT / "scripts" / "pt.py")
            env = dict(os.environ, PT_ARCHIVE_DIR=str(arch))

            r_init = subprocess.run([sys.executable, pt, "init", "TASK-77", "--repo", str(ws)], env=env, text=True, capture_output=True)
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            tdir = ws / "tasks" / "TASK-77"
            self.assertTrue((tdir / "evidence" / "user_inputs").is_dir())
            (tdir / "evidence" / "user_inputs" / "bug.png").write_bytes(b"BUGPNG")

            # Run check-local WITHOUT passing --repo -> must auto-resolve shop-theme via branch TASK-77
            r_local = subprocess.run([sys.executable, pt, "check-local", str(tdir)], env=env, text=True, capture_output=True)
            self.assertEqual(r_local.returncode, 0, r_local.stdout + r_local.stderr)
            self.assertIn("shop-theme", r_local.stdout)

            # Wipe tasks/ then verify init warns and restore recovers binary file
            shutil.rmtree(ws / "tasks")
            r_warn = subprocess.run([sys.executable, pt, "init", "TASK-77", "--repo", str(ws)], env=env, text=True, capture_output=True)
            self.assertIn("[Archive Notice]", r_warn.stdout)

            r_res = subprocess.run([sys.executable, pt, "restore", "TASK-77", "--repo", str(ws), "--force"], env=env, text=True, capture_output=True)
            self.assertEqual(r_res.returncode, 0, r_res.stderr)
            self.assertEqual((tdir / "evidence" / "user_inputs" / "bug.png").read_bytes(), b"BUGPNG")

    def test_visual_scripts_syntax_and_live_url_helper(self):
        helper = SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js"
        bundle = SKILL_ROOT / "scripts" / "visual" / "check_ui_bundle.js"
        self.assertEqual(run_tool(["node", "--check", str(helper)]).returncode, 0)
        self.assertEqual(run_tool(["node", "--check", str(bundle)]).returncode, 0)
        js_check = (
            f"const h = require({json.dumps(str(helper))}); "
            "const u = h.buildLiveUrl('https://example.com/products/x?_ab=0&_fd=0&_sc=1&preview_theme_id=123&variant=456'); "
            "if (u !== 'https://example.com/products/x?variant=456') { console.error(u); process.exit(1); }"
        )
        res = run_tool(["node", "-e", js_check])
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_pt_check_ui_flags_match_bundle_and_multirepo_receipt(self):
        pt_text = (SKILL_ROOT / "scripts" / "pt.py").read_text(encoding="utf-8")
        js_text = (SKILL_ROOT / "scripts" / "visual" / "check_ui_bundle.js").read_text(encoding="utf-8")
        pt_flags = set(re.findall(r'p_ui\.add_argument\(["\'](--[a-z0-9-]+)', pt_text))
        js_flags = set(re.findall(r"a\s*===\s*'(--[a-z0-9-]+)'", js_text))
        self.assertEqual(pt_flags - js_flags, set(), f"pt.py flags missing in check_ui_bundle.js: {pt_flags - js_flags}")

        with tempfile.TemporaryDirectory(prefix="pt_test_multireceipt_") as tmp:
            tdir = Path(tmp) / "MULTI-1"
            (tdir / "evidence" / "probes").mkdir(parents=True)
            (tdir / "evidence" / "probes" / "blast_radius_receipt_sub-a.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
            (tdir / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS\n- [x] **Tier 1**: PASS\n- [x] **AC 1**: PASS\n",
                encoding="utf-8",
            )
            audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")
            res = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_ws_fallback_and_flow_relative_resolution(self):
        # 1. Verify raw RFC-6455 WebSocket fallback works without global WebSocket
        helper = str(SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js")
        ws_test = (
            "const http = require('http'), crypto = require('crypto'); "
            f"const {{ connectRawWebSocket }} = require({json.dumps(helper)}); "
            "const srv = http.createServer((req, res) => res.end('ok')); "
            "srv.on('upgrade', (req, sock) => { "
            "  const acc = crypto.createHash('sha1').update(req.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64'); "
            "  sock.write('HTTP/1.1 101 Switching Protocols\\r\\nUpgrade: websocket\\r\\nConnection: Upgrade\\r\\nSec-WebSocket-Accept: ' + acc + '\\r\\n\\r\\n'); "
            "  sock.on('data', () => { "
            "    const msg = Buffer.from(JSON.stringify({ id: 1, result: { ok: true } })); "
            "    sock.write(Buffer.concat([Buffer.from([0x81, msg.length]), msg])); "
            "  }); "
            "}); "
            "srv.listen(0, '127.0.0.1', async () => { "
            "  const port = srv.address().port; "
            "  const ws = await connectRawWebSocket('ws://127.0.0.1:' + port + '/devtools'); "
            "  ws.onMessage((d) => { const p = JSON.parse(d); if (p.id === 1 && p.result.ok) { ws.close(); srv.close(); process.exit(0); } }); "
            "  ws.send(JSON.stringify({ id: 1 })); "
            "});"
        )
        res_ws = run_tool(["node", "-e", ws_test])
        self.assertEqual(res_ws.returncode, 0, res_ws.stderr)

        # 2. Verify resolve_task_or_repo_file resolves relative --flow from task_dir even when cwd=repo_dir
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        import pt as pt_mod
        with tempfile.TemporaryDirectory(prefix="pt_test_flow_") as tmp:
            tdir = Path(tmp) / "tasks" / "T-1"
            rdir = Path(tmp) / "subrepo"
            (tdir / "evidence" / ".probes").mkdir(parents=True)
            rdir.mkdir()
            flow_file = tdir / "evidence" / ".probes" / "ux_flow_demo.js"
            flow_file.write_text("module.exports = async () => [];", encoding="utf-8")
            resolved = pt_mod.resolve_task_or_repo_file("evidence/.probes/ux_flow_demo.js", str(tdir), str(rdir))
            self.assertEqual(Path(resolved).resolve(), flow_file.resolve())
            # Backward-compat: legacy evidence/probes/ path also resolves to evidence/.probes/
            resolved_legacy = pt_mod.resolve_task_or_repo_file("evidence/probes/ux_flow_demo.js", str(tdir), str(rdir))
            self.assertEqual(Path(resolved_legacy).resolve(), flow_file.resolve())

    def test_audit_api_contract_senior_diff_auth_graphql_and_burst(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class MockHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                if self.path == "/items":
                    if self.headers.get("Authorization") != "Bearer secret-token":
                        self.send_response(401)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(b'{"error":"unauthorized"}')
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"status":"ok","items":[{"id":1,"price":19.5},{"id":2,"price":25.0}]}')
                elif self.path == "/leaky":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"status":"ok"}')
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length).decode("utf-8", errors="ignore")
                if self.path == "/leaky":
                    if "invalid_json" in body:
                        self.send_response(500)
                        self.send_header("Content-Type", "text/plain")
                        self.end_headers()
                        self.wfile.write(b"Traceback (most recent call last):\n  File app.py, line 42")
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(b'{"status":"ok"}')
                    return
                if self.path == "/graphql":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    if "badField" in body:
                        self.wfile.write(b'{"data":null,"errors":[{"message":"Cannot query field badField"}]}')
                    else:
                        self.wfile.write(b'{"data":{"viewer":{"id":"u1"}}}')
                    return
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"error":"bad_json"}')

        srv = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            api_script = str(SKILL_ROOT / "scripts" / "network" / "audit_api_contract.py")
            with tempfile.TemporaryDirectory(prefix="pt_test_api_") as tmp:
                out_ok = Path(tmp) / "ok.json"
                # 1. Passing auth + field assertions + burst + auth guard + redaction
                res = run_tool([
                    sys.executable, api_script,
                    "--url", f"http://127.0.0.1:{port}/items",
                    "--header", "Authorization: Bearer secret-token",
                    "--expect-field", "status==ok",
                    "--expect-field", "items.length>=2",
                    "--probe-auth-guard",
                    "--runs", "6", "--concurrency", "3",
                    "--output", str(out_ok),
                ])
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                raw_ok = out_ok.read_text(encoding="utf-8")
                data = json.loads(raw_ok)
                self.assertEqual(data["verdict"], "PASS")
                self.assertEqual(data["burst"]["runs"], 6)
                self.assertEqual(data["burst"]["warmup"], 1)
                self.assertIsNotNone(data["burst"]["cold_warmup_ms"])
                self.assertIn("state", data["response"]["cache"])
                self.assertNotIn("secret-token", raw_ok)

                # 2. Breaking-change diff vs baseline JSON must FAIL
                base_file = Path(tmp) / "baseline.json"
                base_file.write_text('{"status":"ok","legacyField":123,"items":[{"id":"str-id"}]}', encoding="utf-8")
                res_diff = run_tool([
                    sys.executable, api_script,
                    "--url", f"http://127.0.0.1:{port}/items",
                    "--header", "Authorization: Bearer secret-token",
                    "--baseline-json", str(base_file),
                ])
                self.assertNotEqual(res_diff.returncode, 0)
                self.assertIn("breaking_change_diff", res_diff.stdout)

                # 3. Stack-trace leak on malformed JSON must FAIL
                res_leak = run_tool([
                    sys.executable, api_script,
                    "--url", f"http://127.0.0.1:{port}/leaky",
                    "--method", "POST", "--data", '{"ok":true}',
                    "--probe-auth-guard",
                ])
                self.assertNotEqual(res_leak.returncode, 0)
                self.assertIn("stack", res_leak.stdout.lower())

                # 4. GraphQL errors array must FAIL even on HTTP 200
                res_gql = run_tool([
                    sys.executable, api_script,
                    "--url", f"http://127.0.0.1:{port}/graphql",
                    "--graphql-query", "query { badField }",
                ])
                self.assertNotEqual(res_gql.returncode, 0)
                self.assertIn("GraphQL returned", res_gql.stdout)

                # 5. pt.py check-api accepts positional URL and writes api_receipt_*.json
                pt = str(SKILL_ROOT / "scripts" / "pt.py")
                env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}
                subprocess.run([sys.executable, pt, "init", "API-1", "--repo", tmp], env=env, check=True, capture_output=True)
                res_pt_api = subprocess.run([
                    sys.executable, pt, "check-api", "API-1", f"http://127.0.0.1:{port}/items",
                    "--repo", tmp, "--header", "Authorization: Bearer secret-token",
                    "--expect-field", "status==ok", "--runs", "4", "--concurrency", "2",
                ], env=env, text=True, capture_output=True)
                self.assertEqual(res_pt_api.returncode, 0, res_pt_api.stdout + res_pt_api.stderr)
                self.assertTrue((Path(tmp) / "tasks" / "API-1" / "evidence" / ".probes" / "api_receipt_default.json").exists())
        finally:
            srv.shutdown()
            srv.server_close()

    def test_audit_db_safety_migration_readonly_and_sqlite(self):
        import sqlite3

        db_script = str(SKILL_ROOT / "scripts" / "data" / "audit_db_safety.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_db_") as tmp:
            # 1. Dangerous migration SQL catches lock + destructive hazards
            mig = Path(tmp) / "001_bad.sql"
            mig.write_text(
                "CREATE INDEX idx_orders_email ON orders(email);\n"
                "ALTER TABLE users ALTER COLUMN age TYPE bigint;\n"
                "DROP TABLE legacy_logs;\n",
                encoding="utf-8",
            )
            out_mig = Path(tmp) / "mig_receipt.json"
            res_mig = run_tool([sys.executable, db_script, "--migration-file", str(mig), "--output", str(out_mig)])
            self.assertNotEqual(res_mig.returncode, 0)
            mig_data = json.loads(out_mig.read_text(encoding="utf-8"))
            rules = {f["rule"] for f in mig_data["migrations"]["findings"]}
            self.assertIn("LOCK_NON_CONCURRENT_INDEX", rules)
            self.assertIn("LOCK_ALTER_COLUMN_TYPE", rules)
            self.assertIn("DESTRUCTIVE_DROP_OR_TRUNCATE", rules)

            # 2. Prisma required field without @default caught
            prisma = Path(tmp) / "schema.prisma"
            prisma.write_text("model User {\n  id Int @id\n  tenantId String\n}\n", encoding="utf-8")
            res_p = run_tool([sys.executable, db_script, "--migration-file", str(prisma)])
            self.assertNotEqual(res_p.returncode, 0)
            self.assertIn("PRISMA_REQUIRED_FIELD_NO_DEFAULT", res_p.stdout)

            # 3. Strict read-only SQL guard rejects mutating queries (exit 2)
            sqlite_path = Path(tmp) / "sample.db"
            conn = sqlite3.connect(str(sqlite_path))
            conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, sku TEXT)")
            conn.execute("CREATE INDEX idx_items_sku ON items(sku)")
            conn.execute("INSERT INTO items (sku) VALUES ('SKU-1'), ('SKU-2')")
            conn.commit()
            conn.close()

            res_bad_sql = run_tool([
                sys.executable, db_script,
                "--sqlite", str(sqlite_path),
                "--explain", "DELETE FROM items WHERE id = 1",
            ])
            self.assertEqual(res_bad_sql.returncode, 2)

            # 4. Valid SELECT EXPLAIN QUERY PLAN passes cleanly on read-only SQLite
            out_sq = Path(tmp) / "sqlite_receipt.json"
            res_ok_sql = run_tool([
                sys.executable, db_script,
                "--sqlite", str(sqlite_path),
                "--explain", "SELECT id FROM items WHERE sku = 'SKU-1'",
                "--output", str(out_sq),
            ])
            self.assertEqual(res_ok_sql.returncode, 0, res_ok_sql.stdout + res_ok_sql.stderr)
            sq_data = json.loads(out_sq.read_text(encoding="utf-8"))
            self.assertEqual(sq_data["verdict"], "PASS")
            self.assertEqual(sq_data["explain"]["engine"], "sqlite")

    def test_audit_diff_quality_and_pt_ignore(self):
        dq_script = str(SKILL_ROOT / "scripts" / "security" / "audit_diff_quality.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_dq_") as tmp:
            bad_py = Path(tmp) / "handler.py"
            bad_py.write_text(
                "def get_user(db, uid):\n"
                "    return db.execute(f'SELECT * FROM users WHERE id = {uid}')\n",
                encoding="utf-8",
            )
            res_bad = run_tool([sys.executable, dq_script, "--file", str(bad_py)])
            self.assertNotEqual(res_bad.returncode, 0)
            self.assertIn("SQL_INTERPOLATION", res_bad.stdout)

            warn_py = Path(tmp) / "client.py"
            warn_py.write_text(
                "import requests\n"
                "def fetch_ok(url):\n"
                "    q = f'SELECT id FROM t WHERE x={url}'  # pt-ignore\n"
                "    return requests.get(url)\n",
                encoding="utf-8",
            )
            out_w = Path(tmp) / "dq.json"
            res_w = run_tool([sys.executable, dq_script, "--file", str(warn_py), "--output", str(out_w)])
            self.assertEqual(res_w.returncode, 0, res_w.stdout + res_w.stderr)
            dq_data = json.loads(out_w.read_text(encoding="utf-8"))
            rules = {f["rule"] for f in dq_data["findings"]}
            self.assertNotIn("SQL_INTERPOLATION", rules)
            self.assertIn("MISSING_HTTP_TIMEOUT", rules)

    def test_audit_diff_quality_anti_hardcoding_brownfield_and_untracked(self):
        dq_script = str(SKILL_ROOT / "scripts" / "security" / "audit_diff_quality.py")
        t1_script = str(SKILL_ROOT / "scripts" / "runners" / "verify_tier1.sh")
        with tempfile.TemporaryDirectory(prefix="pt_test_ah_") as tmp:
            repo = Path(tmp) / "store"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "qa.test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "QA Tester"], cwd=repo, check=True)

            (repo / "locales").mkdir()
            (repo / "locales" / "en.json").write_text('{"add": "Add"}\n', encoding="utf-8")
            (repo / "package.json").write_text(json.dumps({"name": "store", "scripts": {}}), encoding="utf-8")

            # Legacy CSS with >=5 hex colors and zero var(-- tokens)
            (repo / "legacy.css").write_text(
                ".a { color: #112233; }\n"
                ".b { color: #223344; }\n"
                ".c { color: #334455; }\n"
                ".d { color: #445566; }\n"
                ".e { color: #556677; }\n",
                encoding="utf-8",
            )
            # Tokenized CSS using var(--
            (repo / "tokenized.css").write_text(
                ".card { color: var(--brand-ink); }\n",
                encoding="utf-8",
            )
            # Existing template using i18n
            (repo / "snippets").mkdir()
            (repo / "snippets" / "existing.liquid").write_text(
                "<p>{{ 'general.hello' | t }}</p>\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

            subprocess.run(["git", "checkout", "-b", "feat/ah"], cwd=repo, check=True, capture_output=True)
            # Brownfield legacy CSS adds another hex color -> should NOT warn
            (repo / "legacy.css").write_text(
                (repo / "legacy.css").read_text(encoding="utf-8") + ".f { color: #667788; }\n",
                encoding="utf-8",
            )
            # Tokenized CSS adds raw hex color -> SHOULD warn
            (repo / "tokenized.css").write_text(
                (repo / "tokenized.css").read_text(encoding="utf-8") + ".badge { color: #e63946; }\n",
                encoding="utf-8",
            )
            # Existing i18n template adds raw copy + Liquid fabricated default
            (repo / "snippets" / "existing.liquid").write_text(
                "<p>{{ 'general.hello' | t }}</p>\n"
                "<button>Add to Cart</button>\n"
                "{{ section.settings.cta | default: 'Shop Now' }}\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "feat: edits"], cwd=repo, check=True, capture_output=True)

            # Untracked new Greenfield files (must be scanned with --include-worktree / default, NOT with --base --head alone)
            (repo / "src").mkdir()
            (repo / "src" / "new_feature.js").write_text(
                'const api = "https://api.acme-shop.test/v1";\n'
                'const label = product.metafields.custom.badge || "Best Seller";\n'
                "const FREE_SHIPPING_THRESHOLD = 150;\n"
                'const gid = "gid://shopify/Product/8472910384";\n'
                'const sup = "https://vendor.acme-shop.test/ok"; // pt-ignore: mandatory\n'
                'const svgNs = "http://www.w3.org/2000/svg";\n'
                'const sch = "https://schema.org";\n'
                'const ex = "https://example.com";\n'
                "const m = opts.method || 'GET';\n"
                "const c = el.cls || 'flex items-center';\n"
                "const v = row.val ?? '';\n",
                encoding="utf-8",
            )
            (repo / "src" / "new_widget.css").write_text(
                ".new-w { color: #e63946; }\n"
                ":root { --brand: #e63946; }\n"
                ".ok-var { color: var(--brand, #e63946); }\n"
                ".ok-bw { color: #000; background: #fff; }\n",
                encoding="utf-8",
            )
            (repo / "src" / "tokens.css").write_text(
                ".t { color: #123456; }\n",
                encoding="utf-8",
            )
            (repo / "src" / "new_card.liquid").write_text(
                "<button>Buy Now</button>\n",
                encoding="utf-8",
            )
            (repo / "config").mkdir()
            (repo / "config" / "constants.ts").write_text(
                'export const API = "https://api.acme-shop.test/v1";\n'
                "export const FREE_SHIPPING_THRESHOLD = 150;\n",
                encoding="utf-8",
            )

            # A. Strict `base...head` (no --include-worktree) must NOT scan untracked files
            r_pr = run_tool([sys.executable, dq_script, str(repo), "--base", "main", "--head", "HEAD", "--json"])
            self.assertEqual(r_pr.returncode, 0, r_pr.stdout + r_pr.stderr)
            pr_data = json.loads(r_pr.stdout)
            pr_files = {f["file"] for f in pr_data["findings"]}
            self.assertNotIn("src/new_feature.js", pr_files)
            self.assertNotIn("src/new_widget.css", pr_files)
            self.assertNotIn("legacy.css", pr_files)
            self.assertIn("tokenized.css", pr_files)
            self.assertIn("snippets/existing.liquid", pr_files)

            # B. Local `--base main --include-worktree` catches ALL 5 anti-hardcoding rules as WARN
            r_wt = run_tool([sys.executable, dq_script, str(repo), "--base", "main", "--include-worktree", "--json"])
            self.assertEqual(r_wt.returncode, 0, r_wt.stdout + r_wt.stderr)
            wt_data = json.loads(r_wt.stdout)
            self.assertEqual(wt_data["verdict"], "PASS_WITH_WARNINGS")
            self.assertEqual(wt_data["critical_count"], 0)
            by_file_rule = {(f["file"], f["rule"]) for f in wt_data["findings"]}

            # True positives
            self.assertIn(("src/new_feature.js", "HARDCODED_URL_OR_ORIGIN"), by_file_rule)
            self.assertIn(("src/new_feature.js", "FABRICATED_DEFAULT_FALLBACK"), by_file_rule)
            self.assertIn(("src/new_feature.js", "HARDCODED_ENTITY_ID_OR_THRESHOLD"), by_file_rule)
            self.assertIn(("snippets/existing.liquid", "FABRICATED_DEFAULT_FALLBACK"), by_file_rule)
            self.assertIn(("snippets/existing.liquid", "HARDCODED_UI_COPY_WITH_I18N"), by_file_rule)
            self.assertIn(("src/new_card.liquid", "HARDCODED_UI_COPY_WITH_I18N"), by_file_rule)
            self.assertIn(("src/new_widget.css", "HARDCODED_DESIGN_TOKEN_COLOR"), by_file_rule)
            self.assertIn(("tokenized.css", "HARDCODED_DESIGN_TOKEN_COLOR"), by_file_rule)

            # False-positive & Brownfield exemptions
            wt_files = {f["file"] for f in wt_data["findings"]}
            self.assertNotIn("legacy.css", wt_files)
            self.assertNotIn("src/tokens.css", wt_files)
            self.assertNotIn("config/constants.ts", wt_files)

            # Verify exact line counts in src/new_feature.js & src/new_widget.css (no exempt/suppressed lines)
            nf_lines = {f["line"] for f in wt_data["findings"] if f["file"] == "src/new_feature.js"}
            self.assertEqual(nf_lines, {1, 2, 3, 4})
            nw_lines = {f["line"] for f in wt_data["findings"] if f["file"] == "src/new_widget.css"}
            self.assertEqual(nw_lines, {1})

            # C. Default mode (no --base) also picks up untracked files
            r_def = run_tool([sys.executable, dq_script, str(repo), "--json"])
            self.assertEqual(r_def.returncode, 0, r_def.stdout + r_def.stderr)
            self.assertIn("src/new_feature.js", {f["file"] for f in json.loads(r_def.stdout)["findings"]})

            # D. --strict exits 1 on WARN findings
            r_strict = run_tool([sys.executable, dq_script, str(repo), "--base", "main", "--include-worktree", "--strict"])
            self.assertNotEqual(r_strict.returncode, 0)

            # E. verify_tier1.sh exits 0 and surfaces PASS_WITH_WARNINGS in Section 2 receipt
            r_t1 = run_tool([resolve_bash(), t1_script, str(repo)])
            self.assertEqual(r_t1.returncode, 0, r_t1.stdout + r_t1.stderr)
            self.assertIn("PASS_WITH_WARNINGS", r_t1.stdout)

        # F. Non-i18n repo with new template must NOT trigger HARDCODED_UI_COPY_WITH_I18N
        with tempfile.TemporaryDirectory(prefix="pt_test_noi18n_") as tmp2:
            repo2 = Path(tmp2) / "plain"
            repo2.mkdir()
            subprocess.run(["git", "init", "-b", "main"], cwd=repo2, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "qa.test@example.com"], cwd=repo2, check=True)
            subprocess.run(["git", "config", "user.name", "QA Tester"], cwd=repo2, check=True)
            (repo2 / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo2, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo2, check=True, capture_output=True)
            (repo2 / "page.html").write_text("<button>Submit Form</button>\n", encoding="utf-8")
            r_plain = run_tool([sys.executable, dq_script, str(repo2), "--json"])
            self.assertEqual(r_plain.returncode, 0, r_plain.stdout + r_plain.stderr)
            self.assertEqual(json.loads(r_plain.stdout)["findings"], [])

    def test_audit_performance_cli_bench_and_pt_commands(self):
        perf_script = str(SKILL_ROOT / "scripts" / "perf" / "audit_performance.py")
        vitals_js = str(SKILL_ROOT / "scripts" / "visual" / "audit_web_vitals.js")
        docker_script = str(SKILL_ROOT / "scripts" / "governance" / "audit_docker_health.py")
        pt = str(SKILL_ROOT / "scripts" / "pt.py")

        # Syntax & --help checks
        self.assertEqual(run_tool(["node", "--check", vitals_js]).returncode, 0)
        self.assertEqual(run_tool(["node", vitals_js, "--help"]).returncode, 0)
        self.assertEqual(run_tool([sys.executable, docker_script, "--help"]).returncode, 0)

        with tempfile.TemporaryDirectory(prefix="pt_test_perf_") as tmp:
            ws = Path(tmp)
            env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}
            init_res = subprocess.run([sys.executable, pt, "init", "PERF-1", "--repo", str(ws)], env=env, text=True, capture_output=True)
            self.assertEqual(init_res.returncode, 0, init_res.stderr)

            # pt.py check-perf CLI benchmark writes perf_receipt_*.json
            res_p = subprocess.run(
                [sys.executable, pt, "check-perf", "PERF-1", "--repo", str(ws),
                 "--cmd", f"{sys.executable} -c \"sum(range(5000))\"", "--runs", "4", "--warmup", "1"],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(res_p.returncode, 0, res_p.stdout + res_p.stderr)
            receipts = list((ws / "tasks" / "PERF-1" / "evidence" / ".probes").glob("perf_receipt_*.json"))
            self.assertTrue(receipts, "Expected perf_receipt_*.json to be created")
            pdata = json.loads(receipts[0].read_text(encoding="utf-8"))
            self.assertIn(pdata["verdict"], ("PASS", "PASS_WITH_WARNINGS"))
            self.assertIn("p95", pdata["cmd_benchmark"]["latency_ms"])

            # Direct audit_performance.py --baseline-cmd works cleanly
            out_b = ws / "bench.json"
            res_b = run_tool([
                sys.executable, perf_script, "--repo", str(ws),
                "--cmd", f"{sys.executable} -c \"pass\"",
                "--baseline-cmd", f"{sys.executable} -c \"pass\"",
                "--runs", "3", "--warmup", "1", "--max-p95-regression-pct", "500",
                "--output", str(out_b),
            ])
            self.assertEqual(res_b.returncode, 0, res_b.stdout + res_b.stderr)
            bdata = json.loads(out_b.read_text(encoding="utf-8"))
            self.assertIn("cmd_regression_pct", bdata)
            self.assertTrue(bdata["cmd_benchmark"]["interleaved"])
            self.assertIsNotNone(bdata["cmd_benchmark"]["cold_ms"])

    def test_auth_matrix_barrier_race_gtm_diff_and_multirepo_drift(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        lock = threading.Lock()
        claimed = {"once": False}

        class StaffHandler(BaseHTTPRequestHandler):
            def log_message(self, *a): return

            def do_GET(self):
                if self.path == "/booking/1":
                    auth = self.headers.get("Authorization", "")
                    if not auth:
                        self.send_response(401); self.end_headers(); self.wfile.write(b'{"error":"unauth"}'); return
                    if auth == "Bearer foreign":
                        self.send_response(404); self.end_headers(); self.wfile.write(b'{"error":"not_found"}'); return
                    if auth == "Bearer leaky_customer":
                        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                        self.wfile.write(b'{"id":1,"internalNote":"secret_admin_note"}'); return
                    if auth == "Bearer admin":
                        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                        self.wfile.write(b'{"id":1,"status":"confirmed","internalNote":"ok"}'); return
                self.send_response(404); self.end_headers()

            def do_POST(self):
                if self.path == "/book-slot":
                    with lock:
                        if claimed["once"]:
                            self.send_response(409); self.end_headers(); self.wfile.write(b'{"error":"already_booked"}')
                        else:
                            claimed["once"] = True
                            self.send_response(201); self.end_headers(); self.wfile.write(b'{"id":"b1"}')
                    return
                if self.path == "/book-buggy":
                    self.send_response(201); self.end_headers(); self.wfile.write(b'{"id":"dup"}')
                    return
                self.send_response(404); self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), StaffHandler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            api_script = str(SKILL_ROOT / "scripts" / "network" / "audit_api_contract.py")
            gtm_script = str(SKILL_ROOT / "scripts" / "network" / "diff_gtm_containers.py")
            extract_js = str(SKILL_ROOT / "scripts" / "visual" / "extract_reference_styles.js")
            self.assertEqual(run_tool(["node", "--check", extract_js]).returncode, 0)
            self.assertEqual(run_tool(["node", extract_js, "--help"]).returncode, 0)

            with tempfile.TemporaryDirectory(prefix="pt_staff_test_") as tmp:
                # 1. AuthZ / IDOR Matrix: PASS case + forbidden field leak FAIL case
                m_ok = Path(tmp) / "matrix_ok.json"
                m_ok.write_text(json.dumps([
                    {"name": "guest", "headers": {}, "expect_status": 401},
                    {"name": "foreign_idor", "headers": {"Authorization": "Bearer foreign"}, "expect_status": [403, 404]},
                    {"name": "admin", "headers": {"Authorization": "Bearer admin"}, "expect_status": 200, "expect_fields": ["status==confirmed"]},
                ]), encoding="utf-8")
                r_mok = run_tool([sys.executable, api_script, "--url", f"http://127.0.0.1:{port}/booking/1", "--auth-matrix", str(m_ok)])
                self.assertEqual(r_mok.returncode, 0, r_mok.stdout + r_mok.stderr)

                m_leak = Path(tmp) / "matrix_leak.json"
                m_leak.write_text(json.dumps([
                    {"name": "customer_leak", "headers": {"Authorization": "Bearer leaky_customer"}, "expect_status": 200, "forbid_fields": ["internalNote"]},
                ]), encoding="utf-8")
                r_mleak = run_tool([sys.executable, api_script, "--url", f"http://127.0.0.1:{port}/booking/1", "--auth-matrix", str(m_leak)])
                self.assertNotEqual(r_mleak.returncode, 0)
                self.assertIn("forbidden_fields_leaked", r_mleak.stdout)

                # 2. Barrier Race-Once: atomic slot PASS (1x201 + 4x409) vs buggy double-book FAIL (5x201)
                r_race_ok = run_tool([
                    sys.executable, api_script, "--url", f"http://127.0.0.1:{port}/book-slot",
                    "--method", "POST", "--race-once", "5",
                ])
                self.assertEqual(r_race_ok.returncode, 0, r_race_ok.stdout + r_race_ok.stderr)
                r_race_bad = run_tool([
                    sys.executable, api_script, "--url", f"http://127.0.0.1:{port}/book-buggy",
                    "--method", "POST", "--race-once", "4",
                ])
                self.assertNotEqual(r_race_bad.returncode, 0)

                # 3. GTM Container Live vs Staging Diff catches DataLayer drift offline
                live_gtm = Path(tmp) / "live_gtm.js"
                stg_gtm = Path(tmp) / "stg_gtm.js"
                live_gtm.write_text('var data = {"resource":{"version":"10","macros":[{"function":"__v","vtp_name":"customer_type","vtp_dataLayerVersion":2}],"tags":[{"function":"__gaawe","vtp_eventName":"purchase"}]}};', encoding="utf-8")
                stg_gtm.write_text('var data = {"resource":{"version":"14","macros":[{"function":"__v","vtp_name":"customer_type","vtp_dataLayerVersion":2},{"function":"__v","vtp_name":"ecommerce.customer_type","vtp_dataLayerVersion":2}],"tags":[{"function":"__gaawe","vtp_eventName":"purchase"}]}};', encoding="utf-8")
                gtm_out = Path(tmp) / "gtm_diff.json"
                r_gtm = run_tool([sys.executable, gtm_script, "--live", str(live_gtm), "--staging", str(stg_gtm), "--search", "customer_type", "--strict-parity", "--output", str(gtm_out)])
                self.assertNotEqual(r_gtm.returncode, 0)
                gdata = json.loads(gtm_out.read_text(encoding="utf-8"))
                self.assertEqual(gdata["verdict"], "DRIFT_DETECTED")
                self.assertIn("ecommerce.customer_type", gdata["diff"]["datalayer_vars_only_in_staging"])

                # 4. Multi-Repo Workspace Drift Scanner
                sys.path.insert(0, str(SKILL_ROOT / "scripts"))
                import pt as pt_mod
                ws = Path(tmp) / "ws"
                for rname in ("repo-a", "repo-b"):
                    rd = ws / rname
                    rd.mkdir(parents=True)
                    subprocess.run(["git", "init", "-q", str(rd)], check=True)
                    subprocess.run(["git", "-C", str(rd), "config", "user.email", "t@e.com"], check=True)
                    subprocess.run(["git", "-C", str(rd), "config", "user.name", "T"], check=True)
                    (rd / "f.txt").write_text("hi\n", encoding="utf-8")
                    subprocess.run(["git", "-C", str(rd), "add", "."], check=True)
                    subprocess.run(["git", "-C", str(rd), "commit", "-q", "-m", "init"], check=True)
                (ws / "repo-b" / "dirty.txt").write_text("x\n", encoding="utf-8")
                drift = pt_mod.scan_workspace_repos_drift(str(ws))
                self.assertEqual(len(drift), 2)
                b_info = next(d for d in drift if d["repo"] == "repo-b")
                self.assertEqual(b_info["dirty"], 1)
        finally:
            srv.shutdown()
            srv.server_close()
    def test_search_hygiene_hidden_probes_attempts_and_script_guard(self):
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")

        with tempfile.TemporaryDirectory(prefix="pt_test_hygiene_") as tmp:
            # 1. Single-repo git: pt init writes to .git/info/exclude (zero git status noise)
            git_repo = Path(tmp) / "single-repo"
            git_repo.mkdir()
            subprocess.run(["git", "init", "-q", str(git_repo)], check=True)
            archive_root = Path(tmp) / "archive"
            env = {**os.environ, "PT_ARCHIVE_DIR": str(archive_root)}

            res_init = subprocess.run(
                [sys.executable, pt, "init", "HYG-1", "--repo", str(git_repo), "--json"],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(res_init.returncode, 0, res_init.stderr)
            exclude_txt = (git_repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertIn("tasks/*/evidence/", exclude_txt)
            self.assertIn("tasks/*/raw_data*.json", exclude_txt)
            self.assertFalse((git_repo / ".ignore").exists(), "Single git repo must not create untracked .ignore")
            self.assertFalse((git_repo / ".gitignore").exists(), "Must not touch tracked .gitignore")

            # 2. Multi-repo workspace root (no .git): pt init writes .ignore at workspace root
            multi_ws = Path(tmp) / "multi-ws"
            multi_ws.mkdir()
            res_ws = subprocess.run(
                [sys.executable, pt, "init", "HYG-2", "--repo", str(multi_ws)],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(res_ws.returncode, 0, res_ws.stderr)
            ignore_txt = (multi_ws / ".ignore").read_text(encoding="utf-8")
            self.assertIn("tasks/*/evidence/", ignore_txt)
            self.assertIn("tasks/*/raw_data*.json", ignore_txt)

            # 3. audit_task_health allows evidence/.probes/ux_flow_*.js, blocks ad-hoc scripts & evidence/attempts/
            tdir = git_repo / "tasks" / "HYG-1"
            (tdir / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS (1/1 PASS)\n"
                "- [x] **AC 1**: PASS\n\n"
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option B: Final QA & Client Handover Comment\n"
                "Hi @QA,\n\n"
                "- Scenario 1: Visit https://example.com/pdp/demo and confirm layout.\n\n"
                "## 6. Closure\n",
                encoding="utf-8",
            )
            (tdir / "evidence" / ".probes" / "ux_flow_valid.js").write_text("module.exports = async () => [];", encoding="utf-8")
            res_ok = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout)

            # Stray script inside evidence/.probes/ -> FAIL
            bad_probe = tdir / "evidence" / ".probes" / "verify_uat.mjs"
            bad_probe.write_text("console.log(1);", encoding="utf-8")
            res_bad_probe = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(res_bad_probe.returncode, 0)
            self.assertIn("Illegal scratch/source file", "\n".join(json.loads(res_bad_probe.stdout)["gaps"]))
            bad_probe.unlink()

            # Forbidden evidence/scripts/ -> FAIL
            (tdir / "evidence" / "scripts").mkdir(parents=True)
            (tdir / "evidence" / "scripts" / "inspect.py").write_text("print(1)", encoding="utf-8")
            res_bad_dir = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(res_bad_dir.returncode, 0)
            self.assertIn("evidence/scripts/", "\n".join(json.loads(res_bad_dir.stdout)["gaps"]))
            shutil.rmtree(tdir / "evidence" / "scripts")

            # Leaked source copy in evidence/attempts/ -> audit FAILs, pt handover auto-archives & prunes it -> PASS
            (tdir / "evidence" / "attempts" / "cp_1").mkdir(parents=True)
            (tdir / "evidence" / "attempts" / "cp_1" / "main-cart.liquid").write_text("<div>old</div>", encoding="utf-8")
            res_att = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(res_att.returncode, 0)
            self.assertIn("evidence/attempts/", "\n".join(json.loads(res_att.stdout)["gaps"]))

            res_ho = subprocess.run([sys.executable, pt, "handover", str(tdir)], env=env, text=True, capture_output=True)
            self.assertEqual(res_ho.returncode, 0, res_ho.stdout + res_ho.stderr)
            self.assertFalse((tdir / "evidence" / "attempts").exists(), "pt handover should prune workspace evidence/attempts/")
            self.assertTrue((archive_root / "single-repo" / "HYG-1" / "attempts" / "cp_1" / "main-cart.liquid").exists())

            # pt restore must NOT re-introduce attempts/ back into workspace
            res_rs = subprocess.run([sys.executable, pt, "restore", "HYG-1", "--repo", str(git_repo), "--force"], env=env, text=True, capture_output=True)
            self.assertEqual(res_rs.returncode, 0, res_rs.stdout + res_rs.stderr)
            self.assertFalse((tdir / "attempts").exists())
            self.assertFalse((tdir / "evidence" / "attempts").exists())

            # 4. PRE-CHECK PASS linking only r0_* baseline shots must NOT false-fail on missing ui_audit_*.json
            pre_dir = git_repo / "tasks" / "HYG-PRE"
            (pre_dir / "evidence" / "screenshots").mkdir(parents=True)
            (pre_dir / "evidence" / ".probes").mkdir(parents=True)
            (pre_dir / "evidence" / "screenshots" / "r0_baseline_1440.png").write_bytes(b"png")
            (pre_dir / "evidence" / ".probes" / "blast_radius_receipt.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
            (pre_dir / "01_requirement.md").write_text("- **Status**: PRE-CHECK PASS (AWAITING DEPLOY)\n", encoding="utf-8")
            (pre_dir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY\n"
                "- [x] **Tier 1**: PASS\n"
                "- [ ] **AC 1**: NOT RUN (Pending Deploy) — baseline [shot](evidence/screenshots/r0_baseline_1440.png)\n",
                encoding="utf-8",
            )
            res_pre = run_tool([sys.executable, audit, str(pre_dir), "--json"])
            pre_data = json.loads(res_pre.stdout)
            self.assertEqual(pre_data["readiness"], "GATE_VERIFIED")
            self.assertEqual(pre_data["total_gaps"], 0)
            self.assertEqual(run_tool([sys.executable, audit, str(pre_dir)]).returncode, 0)

    def test_portable_config_placeholder_guard_and_worktree_preflight(self):
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")
        preflight = str(SKILL_ROOT / "scripts" / "git" / "git_preflight.sh")

        with tempfile.TemporaryDirectory(prefix="pt_test_portable_") as tmp:
            # 1. PT_WORKSPACES_ROOT resolves tasks in arbitrary custom workspace without /var/www/html
            custom_ws = Path(tmp) / "custom_projects"
            proj = custom_ws / "alpha-app"
            tdir = proj / "tasks" / "PORT-7"
            tdir.mkdir(parents=True)
            (tdir / "01_requirement.md").write_text("- **Status**: IN PROGRESS\n", encoding="utf-8")
            env = {**os.environ, "PT_WORKSPACES_ROOT": str(custom_ws), "PT_DISABLE_ARCHIVE": "1"}
            res_init = subprocess.run(
                [sys.executable, pt, "init", "PORT-7", "--json"],
                cwd=tmp, env=env, text=True, capture_output=True,
            )
            self.assertEqual(res_init.returncode, 0, res_init.stderr)
            self.assertEqual(Path(json.loads(res_init.stdout)["task_dir"]).resolve(), tdir.resolve())

            # 2. Phase C check-* lazily creates template_03 with clean NOT STARTED (no multi-verdict placeholder)
            self.assertFalse((tdir / "03_verification_and_handover.md").exists())
            res_c = subprocess.run(
                [sys.executable, pt, "check-perf", "PORT-7", "--repo", str(proj), "--cmd", f"{sys.executable} -c \"pass\"", "--runs", "2", "--warmup", "0"],
                cwd=tmp, env=env, text=True, capture_output=True,
            )
            self.assertEqual(res_c.returncode, 0, res_c.stdout + res_c.stderr)
            t03_txt = (tdir / "03_verification_and_handover.md").read_text(encoding="utf-8")
            self.assertIn("VERDICT: NOT STARTED", t03_txt)
            # Inject unreplaced placeholder verdict -> audit_task_health MUST flag it
            (tdir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS (Y/Y PASS) | VERDICT: BLOCKED\n",
                encoding="utf-8",
            )
            res_ph = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertIn("Unreplaced template placeholder", "\n".join(json.loads(res_ph.stdout)["gaps"]))

            # 3. git_preflight.sh ignores .browser/ and suggests git worktree add on dirty different branch
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@e.com"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"], check=True)
            (repo / "a.txt").write_text("v1\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)
            (repo / ".browser").mkdir()
            (repo / ".browser" / "state.json").write_text("{}", encoding="utf-8")
            # Only .browser/ untracked -> clean exit 0 (branch switch needed, not dirty error)
            r_clean = run_tool([resolve_bash(), preflight, "TASK-2", "main"], cwd=str(repo))
            self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
            # Dirty tracked file on main while targeting TASK-2 -> exit 2 + git worktree tip
            (repo / "a.txt").write_text("v2\n", encoding="utf-8")
            r_dirty = run_tool([resolve_bash(), preflight, "TASK-2", "main"], cwd=str(repo))
            self.assertEqual(r_dirty.returncode, 2)
            self.assertIn("git worktree add", r_dirty.stderr)

    def test_phase_branch_blast_radius_and_et_only_non_code_health(self):
        blast = str(SKILL_ROOT / "scripts" / "security" / "audit_blast_radius.py")
        health = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")

        with tempfile.TemporaryDirectory(prefix="pt_test_phase_") as tmp:
            ws = Path(tmp)
            repo = ws / "theme-repo"
            repo.mkdir()
            run_tool(["git", "init", "-b", "master"], cwd=str(repo))
            run_tool(["git", "config", "user.email", "dev@example.com"], cwd=str(repo))
            run_tool(["git", "config", "user.name", "Dev"], cwd=str(repo))
            (repo / "README.md").write_text("old\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "master init"], cwd=str(repo))

            # Create long-lived phase branch with many unrelated phase files
            run_tool(["git", "checkout", "-b", "phase-2"], cwd=str(repo))
            for i in range(10):
                (repo / f"phase_file_{i}.js").write_text(f"export const x = {i};\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "bootstrap phase-2 theme"], cwd=str(repo))

            # Now work on a single task touching only README.md in working tree
            (repo / "README.md").write_text("updated\n", encoding="utf-8")
            tdir = ws / "tasks" / "TASK-PHASE-1"
            tdir.mkdir(parents=True)
            (tdir / "02_analysis_and_estimation.md").write_text(
                "- **Base Branch**: `phase-2`\n\n## 2. Expected File Changes\n- `README.md`\n",
                encoding="utf-8",
            )
            res_br = run_tool([sys.executable, blast, str(tdir), str(repo)])
            self.assertEqual(res_br.returncode, 0, res_br.stdout + res_br.stderr)
            self.assertNotIn("phase_file_0.js", res_br.stdout)

            # ET-ONLY task (no 03 file) passes health audit as GATE_VERIFIED
            t_et = ws / "tasks" / "ET-1"
            t_et.mkdir(parents=True)
            (t_et / "01_requirement.md").write_text("- **Status**: IN PROGRESS (ET-ONLY)\n", encoding="utf-8")
            (t_et / "02_analysis_and_estimation.md").write_text("- **Execution Profile**: INVESTIGATE / ET-ONLY\n", encoding="utf-8")
            res_et = run_tool([sys.executable, health, str(t_et), "--json"])
            et_data = json.loads(res_et.stdout)
            self.assertEqual(et_data["readiness"], "GATE_VERIFIED")
            self.assertEqual(et_data["total_gaps"], 0)

            # Non-code audit task (Feature Branch: N/A) does NOT require remote_receipt.json
            t_nc = ws / "tasks" / "AUDIT-1"
            t_nc.mkdir(parents=True)
            (t_nc / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (t_nc / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: READY / PASS\n"
                "- **Feature Branch**: `N/A` (Non-code audit)\n"
                "- [x] **Tier 2: Live Audit**: PASS — Checked https://example.com\n"
                "- [x] **AC 1**: PASS\n",
                encoding="utf-8",
            )
            res_nc = run_tool([sys.executable, health, str(t_nc), "--json"])
            self.assertEqual(res_nc.returncode, 0, res_nc.stdout)
            self.assertEqual(json.loads(res_nc.stdout)["readiness"], "READY_FOR_HANDOVER")

    def test_check_ui_bundle_eval_syntax_identity_setting_and_pt_stats(self):
        # 1. Verify embedded evaluateDomAudit template string in check_ui_bundle.js parses with zero SyntaxError
        bundle_src = (SKILL_ROOT / "scripts" / "visual" / "check_ui_bundle.js").read_text(encoding="utf-8")
        js_parse_check = (
            f"const src = {json.dumps(bundle_src)};"
            "const m = src.match(/async function evaluateDomAudit[\\s\\S]*?expression:\\s*`([\\s\\S]*?)`,\\s*returnByValue/);"
            "if (!m) { console.error('evaluateDomAudit template not found'); process.exit(2); }"
            "const rendered = m[1].replace(/\\$\\{[^}]+\\}/g, 'null');"
            "new Function(rendered);"
            "console.log('EVAL_SYNTAX_OK');"
        )
        res_js = run_tool(["node", "-e", js_parse_check])
        self.assertEqual(res_js.returncode, 0, res_js.stdout + res_js.stderr)
        self.assertIn("EVAL_SYNTAX_OK", res_js.stdout)

        # 2. Verify configurable forbidden_identity_terms in lint_handover.py & audit_blast_radius.py
        linter = str(SKILL_ROOT / "scripts" / "governance" / "lint_handover.py")
        blast = str(SKILL_ROOT / "scripts" / "security" / "audit_blast_radius.py")
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_ident_") as tmp:
            ho = Path(tmp) / "qa_handover.md"
            ho.write_text("Hi @QA,\n- Scenario 1: Sign up with acme.test1@example.com on https://example.com/checkout.\n", encoding="utf-8")
            # Blocked when configured via PT_FORBIDDEN_IDENTITY_TERMS
            r_blk = subprocess.run([sys.executable, linter, str(ho)], env={**os.environ, "PT_FORBIDDEN_IDENTITY_TERMS": "acme,acmecorp"}, text=True, capture_output=True)
            self.assertNotEqual(r_blk.returncode, 0)
            self.assertIn("FORBIDDEN_IDENTITY_LEAK", r_blk.stdout)
            # Clean when configured for a different company
            r_ok = subprocess.run([sys.executable, linter, str(ho)], env={**os.environ, "PT_FORBIDDEN_IDENTITY_TERMS": "otherco"}, text=True, capture_output=True)
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout)

            # Blast radius catches forbidden identity added in git diff
            repo = Path(tmp) / "proj"
            repo.mkdir()
            run_tool(["git", "init", "-b", "main"], cwd=str(repo))
            run_tool(["git", "config", "user.email", "qa@example.com"], cwd=str(repo))
            run_tool(["git", "config", "user.name", "QA"], cwd=str(repo))
            (repo / "app.js").write_text("export const x = 1;\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "init"], cwd=str(repo))
            (repo / "app.js").write_text("export const testEmail = 'acme.qa@example.com';\n", encoding="utf-8")
            tdir = repo / "tasks" / "STAT-1"
            tdir.mkdir(parents=True)
            (tdir / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir / "02_analysis_and_estimation.md").write_text(
                "- **Execution Profile**: BUILD\n- **Dev ET**: 2.0h\n\n## 2. Expected File Changes\n- `app.js`\n",
                encoding="utf-8",
            )
            r_br = subprocess.run([sys.executable, blast, str(tdir), str(repo)], env={**os.environ, "PT_FORBIDDEN_IDENTITY_TERMS": "acme"}, text=True, capture_output=True)
            self.assertNotEqual(r_br.returncode, 0)
            self.assertIn("FORBIDDEN_IDENTITY_LEAK", r_br.stdout)

            # 3. Verify pt.py stats returns structured JSON metrics (including backticked & blank Execution Profile)
            tdir2 = repo / "tasks" / "STAT-2"
            tdir2.mkdir(parents=True)
            (tdir2 / "01_requirement.md").write_text("- **Status**: COMPLETED\n", encoding="utf-8")
            (tdir2 / "02_analysis_and_estimation.md").write_text(
                "- **Execution Profile**: `CRITICAL` (Mechanism: payment)\n- **Dev ET**: 4.0h\n",
                encoding="utf-8",
            )
            tdir3 = repo / "tasks" / "STAT-3"
            tdir3.mkdir(parents=True)
            (tdir3 / "01_requirement.md").write_text("- **Status**: INIT\n", encoding="utf-8")
            (tdir3 / "02_analysis_and_estimation.md").write_text(
                "- **Execution Profile**:   \n- **Dev ET**: 1.0h\n",
                encoding="utf-8",
            )
            r_st = subprocess.run([sys.executable, pt, "stats", "--repo", str(repo), "--days", "7", "--brain-dir", str(tmp), "--json"], text=True, capture_output=True)
            self.assertEqual(r_st.returncode, 0, r_st.stdout + r_st.stderr)
            sdata = json.loads(r_st.stdout)
            self.assertEqual(sdata["count"], 3)
            by_task = {t["task"]: t for t in sdata["tasks"]}
            self.assertEqual(by_task["STAT-1"]["et_hr"], 2.0)
            self.assertEqual(by_task["STAT-1"]["profile"], "BUILD")
            self.assertEqual(by_task["STAT-2"]["profile"], "CRITICAL")
            self.assertEqual(by_task["STAT-3"]["profile"], "?")

            # 4. Verify lint_handover.py honors PT_LOCAL_CONFIG for forbidden_identity_terms
            custom_cfg = Path(tmp) / "custom_local.json"
            custom_cfg.write_text(json.dumps({"forbidden_identity_terms": ["customsecretco"]}), encoding="utf-8")
            ho_cfg = Path(tmp) / "ho_cfg.md"
            ho_cfg.write_text("Hi @QA,\n- Test customsecretco.qa@example.com on https://example.com\n", encoding="utf-8")
            env_cfg = {k: v for k, v in os.environ.items() if k != "PT_FORBIDDEN_IDENTITY_TERMS"}
            env_cfg["PT_LOCAL_CONFIG"] = str(custom_cfg)
            r_cfg = subprocess.run([sys.executable, linter, str(ho_cfg)], env=env_cfg, text=True, capture_output=True)
            self.assertNotEqual(r_cfg.returncode, 0, r_cfg.stdout)
            self.assertIn("FORBIDDEN_IDENTITY_LEAK", r_cfg.stdout)

    def test_skill_json_tools_in_sync_and_cross_platform_guards(self):
        sj = json.loads((SKILL_ROOT / "skill.json").read_text(encoding="utf-8"))
        for _, rel_dir in sj["structure"]["directories"].items():
            self.assertTrue((SKILL_ROOT / rel_dir).is_dir(), f"Missing skill.json directory: {rel_dir}")

        declared = {t["entrypoint"] for t in sj["tools"]}
        for ep in declared:
            self.assertTrue((SKILL_ROOT / ep).is_file(), f"Missing skill.json tool entrypoint: {ep}")

        actual_scripts = set()
        for root, dirs, files in os.walk(SKILL_ROOT / "scripts"):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in files:
                if fn.endswith((".py", ".sh", ".js")) and not fn.startswith("_"):
                    actual_scripts.add(Path(root, fn).relative_to(SKILL_ROOT).as_posix())
        self.assertEqual(declared, actual_scripts, f"skill.json tools drift: missing={actual_scripts - declared}, extra={declared - actual_scripts}")

        # Cross-platform handover path guard catches Windows drive paths as well as POSIX paths
        linter = str(SKILL_ROOT / "scripts" / "governance" / "lint_handover.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_winpath_") as tmp:
            for win_path in (r"C:\Users\dev\shot.png", "D:/Projects/app/src.ts"):
                ho = Path(tmp) / "qa_handover.md"
                ho.write_text(f"Hi @QA,\n- Check {win_path} on https://example.com\n", encoding="utf-8")
                res = run_tool([sys.executable, linter, str(ho)])
                self.assertNotEqual(res.returncode, 0, f"Windows local path was not blocked: {win_path}")
                self.assertIn("NO_LOCAL_EVIDENCE_PATHS", res.stdout)

        # _cdp_helper.js parses cleanly and supports win32 & darwin Chrome resolution
        cdp_helper = SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js"
        res_node = run_tool(["node", "--check", str(cdp_helper)])
        self.assertEqual(res_node.returncode, 0, res_node.stderr)
        cdp_src = cdp_helper.read_text(encoding="utf-8")
        self.assertIn("process.platform === 'win32'", cdp_src)
        self.assertIn("process.platform === 'darwin'", cdp_src)

        # pt.py has zero unclosed top-level open(...) reads
        pt_src = (SKILL_ROOT / "scripts" / "pt.py").read_text(encoding="utf-8")
        unclosed = [line.strip() for line in pt_src.splitlines() if "open(" in line and "with open(" not in line and "def " not in line]
        self.assertEqual(unclosed, [], f"Found unclosed open() calls in pt.py: {unclosed}")

        # .gitattributes enforces LF on *.sh and all shell scripts currently have zero CRLF bytes
        gitattr = (SKILL_ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("*.sh text eol=lf", gitattr)
        for sh_file in (SKILL_ROOT / "scripts").rglob("*.sh"):
            raw_bytes = sh_file.read_bytes()
            self.assertNotIn(b"\r\n", raw_bytes, f"CRLF detected in shell script: {sh_file}")

    def test_tasks_index_auto_generated_by_init_and_handover(self):
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_idx_") as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            run_tool(["git", "init", "-q"], cwd=str(repo))
            (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")

            r_init = run_tool([sys.executable, pt, "init", "DEMO-901", "--repo", str(repo), "--json"], cwd=str(repo))
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            payload = json.loads(r_init.stdout)
            idx_path = repo / "tasks" / "_index.md"
            self.assertTrue(idx_path.is_file(), "pt.py init must auto-generate tasks/_index.md")
            self.assertEqual(payload.get("tasks_index"), str(idx_path))
            self.assertIn("DEMO-901", idx_path.read_text(encoding="utf-8"))

            # Populate 02 affected files & 03 Next Action, then refresh via handover
            tdir = repo / "tasks" / "DEMO-901"
            (tdir / "01_requirement.md").write_text("# Req\n- **Status**: IN PROGRESS\n", encoding="utf-8")
            (tdir / "02_analysis_and_estimation.md").write_text(
                "# Analysis\n- **Expected Branch**: `feat/DEMO-901`\n## 2. Affected Files\n- `src/cart.ts`\n",
                encoding="utf-8",
            )
            (tdir / "03_verification_and_handover.md").write_text(
                "# Verification\n- **Overall Verdict**: VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY\n- **Next Action**: Merge PR and verify staging URL\n",
                encoding="utf-8",
            )
            run_tool([sys.executable, pt, "handover", "DEMO-901", "--repo", str(repo)], cwd=str(repo))
            idx_text = idx_path.read_text(encoding="utf-8")
            self.assertIn("`feat/DEMO-901`", idx_text)
            self.assertIn("`src/cart.ts`", idx_text)
            self.assertIn("Merge PR and verify staging URL", idx_text)

    def test_lazy_03_creation_and_index_placeholder_guard(self):
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
        import pt as pt_mod

        with tempfile.TemporaryDirectory(prefix="pt_test_lazy03_") as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            run_tool(["git", "init", "-q", "-b", "main"], cwd=str(repo))
            run_tool(["git", "config", "user.email", "t@e.com"], cwd=str(repo))
            run_tool(["git", "config", "user.name", "T"], cwd=str(repo))
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "init"], cwd=str(repo))

            env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}
            r_init = subprocess.run([sys.executable, pt, "init", "LAZY-1", "--repo", str(repo), "--json"], env=env, text=True, capture_output=True)
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            tdir = repo / "tasks" / "LAZY-1"
            self.assertTrue((tdir / "01_requirement.md").is_file())
            self.assertTrue((tdir / "02_analysis_and_estimation.md").is_file())
            self.assertFalse((tdir / "03_verification_and_handover.md").exists())

            # Running Phase C check-local lazily creates 03_verification_and_handover.md and preserves custom edits thereafter
            r_loc = subprocess.run([sys.executable, pt, "check-local", "LAZY-1", "--repo", str(repo)], env=env, text=True, capture_output=True)
            self.assertEqual(r_loc.returncode, 0, r_loc.stdout + r_loc.stderr)
            p03 = tdir / "03_verification_and_handover.md"
            self.assertTrue(p03.is_file())
            p03.write_text("# Custom 03\n- **Overall Verdict**: VERDICT: READY / PASS\n", encoding="utf-8")
            subprocess.run([sys.executable, pt, "check-local", "LAZY-1", "--repo", str(repo)], env=env, text=True, capture_output=True)
            self.assertIn("# Custom 03", p03.read_text(encoding="utf-8"))

            # Epic check-perf lazily creates epic template_03
            r_ep = subprocess.run([sys.executable, pt, "init", "EPIC-2", "--epic", "--repo", str(repo)], env=env, text=True, capture_output=True)
            self.assertEqual(r_ep.returncode, 0, r_ep.stderr)
            ep_dir = repo / "tasks" / "EPIC-2"
            self.assertFalse((ep_dir / "03_verification_and_handover.md").exists())
            r_ep_c = subprocess.run(
                [sys.executable, pt, "check-perf", "EPIC-2", "--repo", str(repo), "--cmd", f"{sys.executable} -c \"pass\"", "--runs", "2", "--warmup", "0"],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(r_ep_c.returncode, 0, r_ep_c.stdout + r_ep_c.stderr)
            self.assertIn("(Epic Aggregated)", (ep_dir / "03_verification_and_handover.md").read_text(encoding="utf-8"))

            # Placeholder guard in _extract_task_index_row ignores template placeholders
            ph_dir = repo / "tasks" / "PH-1"
            ph_dir.mkdir(parents=True)
            (ph_dir / "01_requirement.md").write_text("- **Status**: [IN PROGRESS | COMPLETED]\n", encoding="utf-8")
            (ph_dir / "02_analysis_and_estimation.md").write_text("## 2. Expected File Changes\n- `path/to/file1.ext`\n", encoding="utf-8")
            (ph_dir / "03_verification_and_handover.md").write_text(
                "- **Overall Verdict**: VERDICT: NOT STARTED\n- **Next Action**: `<Single concrete next step>`\n",
                encoding="utf-8",
            )
            row = pt_mod._extract_task_index_row(str(ph_dir))
            self.assertEqual(row["status"], "NOT STARTED")
            self.assertEqual(row["files"], "-")
            self.assertEqual(row["next_action"], "Approve 02 -> Code -> check-local")
            (ph_dir / "03_verification_and_handover.md").unlink()
            self.assertEqual(pt_mod._extract_task_index_row(str(ph_dir))["status"], "INIT")

    def test_p0_runtime_fixes_and_schema_contracts(self):
        # 1. audit_api_contract dot-path forbid_fields (was NameError: extract_dot_path)
        sys.path.insert(0, str(SKILL_ROOT / "scripts" / "network"))
        import audit_api_contract as api_mod
        hits = api_mod.find_forbidden_keys({"user": {"password_hash": "abc123", "name": "ok"}}, ["user.password_hash"])
        self.assertEqual(hits, ["user.password_hash=str"])

        # 2. audit_blast_radius: Section 7 Delta Plan + working tree & untracked secret scan + line accuracy + --no-strict + schema enum
        br = str(SKILL_ROOT / "scripts" / "security" / "audit_blast_radius.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_br_p0_") as tmp:
            repo = Path(tmp) / "repo"
            tdir = repo / "tasks" / "BR-1"
            (repo / "src").mkdir(parents=True)
            tdir.mkdir(parents=True)
            run_tool(["git", "init", "-q", "-b", "main"], cwd=str(repo))
            run_tool(["git", "config", "user.email", "qa@example.com"], cwd=str(repo))
            run_tool(["git", "config", "user.name", "QA"], cwd=str(repo))
            (repo / "src" / "a.js").write_text("const l1 = 1;\nconst l2 = 2;\nconst l3 = 3;\nconst l4 = 4;\n", encoding="utf-8")
            (repo / "src" / "b.js").write_text("export const b = 1;\n", encoding="utf-8")
            run_tool(["git", "add", "."], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "init"], cwd=str(repo))
            run_tool(["git", "checkout", "-q", "-b", "BR-1"], cwd=str(repo))

            # Commit change in src/a.js (so branch diff is non-empty!)
            (repo / "src" / "a.js").write_text("const l1 = 1;\nconst l2 = 2;\nconst l3 = 3;\nconst l4 = 40;\n", encoding="utf-8")
            run_tool(["git", "add", "src/a.js"], cwd=str(repo))
            run_tool(["git", "commit", "-q", "-m", "round 1"], cwd=str(repo))

            # Round 2 Delta Plan declares src/b.js in Section 7; modify src/b.js + add untracked file with secret
            (tdir / "02_analysis_and_estimation.md").write_text(
                "## 2. Expected File Changes\n- `src/a.js`\n\n## 4. ET\n- 1h\n\n## 7. Delta Plan\n- `src/b.js`\n",
                encoding="utf-8",
            )
            (repo / "src" / "b.js").write_text("export const b = 2;\n", encoding="utf-8")
            (repo / "src" / "new_untracked.js").write_text("const ok = 1;\nconst key = 'AKIAIOSFODNN7EXAMPLE';\n", encoding="utf-8")

            out_json = Path(tmp) / "blast.json"
            res_sec = run_tool([sys.executable, br, str(tdir), str(repo), "--output", str(out_json)])
            self.assertNotEqual(res_sec.returncode, 0)
            receipt = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn("src/b.js", receipt["audit"]["declared_files"])
            sec_hits = [v for v in receipt["audit"]["violations"] if v["type"] == "SECRET_LEAK"]
            self.assertTrue(sec_hits, f"Expected secret in untracked file to be caught: {receipt}")
            self.assertEqual(sec_hits[0]["file"], "src/new_untracked.js")
            self.assertEqual(sec_hits[0]["line"], 2)

            # Remove secret, test --no-strict downgrades undeclared file to WARNING (exit 0)
            (repo / "src" / "new_untracked.js").write_text("const clean = true;\n", encoding="utf-8")
            res_nostrict = run_tool([sys.executable, br, str(tdir), str(repo), "--no-strict", "--output", str(out_json)])
            self.assertEqual(res_nostrict.returncode, 0, res_nostrict.stdout + res_nostrict.stderr)
            receipt2 = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(receipt2["verdict"], "WARNING")
            # Validate receipt types against blast_radius_receipt.schema.json enum
            br_schema = json.loads((SKILL_ROOT / "schemas" / "blast_radius_receipt.schema.json").read_text(encoding="utf-8"))
            allowed_vtypes = set(br_schema["properties"]["audit"]["properties"]["violations"]["items"]["properties"]["type"]["enum"])
            self.assertIn("FORBIDDEN_IDENTITY_LEAK", allowed_vtypes)
            for v in receipt2["audit"]["violations"]:
                self.assertIn(v["type"], allowed_vtypes)

        # 3. lint_handover Option A guard + narrower ext_triggers
        linter = str(SKILL_ROOT / "scripts" / "governance" / "lint_handover.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_ho_p0_") as tmp:
            tdir = Path(tmp) / "PRE-1"
            tdir.mkdir()
            (tdir / "03_verification_and_handover.md").write_text(
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option A: PR / Tech Lead Handoff\n"
                "- Ran `yarn type-check` on `src/cart.ts`.\n",
                encoding="utf-8",
            )
            r_opta = run_tool([sys.executable, linter, str(tdir), "--json"])
            self.assertEqual(r_opta.returncode, 0, r_opta.stdout + r_opta.stderr)
            self.assertEqual(json.loads(r_opta.stdout)["option_kind"], "option_a")

            optb = Path(tmp) / "optb.md"
            optb.write_text(
                "Hi @QA,\n\n- Scenario 1: Open https://example.com/pdp on mobile app browser and toggle the size dropdown.\n",
                encoding="utf-8",
            )
            r_optb = run_tool([sys.executable, linter, str(optb), "--json"])
            self.assertEqual(r_optb.returncode, 0, r_optb.stdout)
            self.assertEqual(json.loads(r_optb.stdout)["warnings"], [])

        # 4. audit_db_safety multiline SQL statements (no false positive on multiline DELETE+WHERE; catches multiline ALTER)
        db_script = str(SKILL_ROOT / "scripts" / "data" / "audit_db_safety.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_db_p0_") as tmp:
            ok_sql = Path(tmp) / "002_safe_delete.sql"
            ok_sql.write_text("DELETE FROM temp_sessions\n  WHERE expired_at < NOW();\n", encoding="utf-8")
            r_ok_sql = run_tool([sys.executable, db_script, "--migration-file", str(ok_sql)])
            self.assertEqual(r_ok_sql.returncode, 0, r_ok_sql.stdout + r_ok_sql.stderr)

            bad_sql = Path(tmp) / "003_multiline_alter.sql"
            bad_sql.write_text("ALTER TABLE users\n  ALTER COLUMN phone TYPE text;\n", encoding="utf-8")
            r_bad_sql = run_tool([sys.executable, db_script, "--migration-file", str(bad_sql)])
            self.assertNotEqual(r_bad_sql.returncode, 0)
            self.assertIn("LOCK_ALTER_COLUMN_TYPE", r_bad_sql.stdout)

        # 5. lint_template_syntax: preserve line numbers after multiline comment + {% liquid %} OS 2.0 support
        tpl_linter = str(SKILL_ROOT / "scripts" / "syntax" / "lint_template_syntax.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_liq_p0_") as tmp:
            f_comment = Path(tmp) / "comment_lines.liquid"
            f_comment.write_text(
                "{% comment %}\nline 2\nline 3\n{% endcomment %}\n{% if a %}\n  <p>ok</p>\n",
                encoding="utf-8",
            )
            r_cm = run_tool([sys.executable, tpl_linter, str(f_comment), "--json"])
            self.assertNotEqual(r_cm.returncode, 0)
            cm_issues = json.loads(r_cm.stdout)["issues"]
            self.assertEqual(cm_issues[0]["line"], 5)

            f_liq_ok = Path(tmp) / "ok_liquid_block.liquid"
            f_liq_ok.write_text(
                "{% liquid\n  # OS 2.0 comment\n  assign x = 1\n  if x == 1\n    echo x\n  endif\n%}\n",
                encoding="utf-8",
            )
            self.assertEqual(run_tool([sys.executable, tpl_linter, str(f_liq_ok)]).returncode, 0)

            f_liq_bad = Path(tmp) / "bad_liquid_block.liquid"
            f_liq_bad.write_text(
                "{% liquid\n  if (a == 1 or b == 2)\n    echo a\n  end if\n%}\n",
                encoding="utf-8",
            )
            r_lb = run_tool([sys.executable, tpl_linter, str(f_liq_bad), "--json"])
            self.assertNotEqual(r_lb.returncode, 0)
            lb_types = {i["type"] for i in json.loads(r_lb.stdout)["issues"]}
            self.assertIn("LIQUID_GROUPING_PARENS", lb_types)
            self.assertIn("SPACED_END_TAG", lb_types)

        # 6. verify_tier1.sh surfaces stderr tail on Node failure and emits `- [ ]` when FAILED
        t1_script = str(SKILL_ROOT / "scripts" / "runners" / "verify_tier1.sh")
        with tempfile.TemporaryDirectory(prefix="pt_test_t1_p0_") as tmp:
            (Path(tmp) / "node_modules").mkdir()
            (Path(tmp) / "package.json").write_text(
                json.dumps({"name": "demo", "scripts": {"build": "node -e \"console.error('BOOM_MARKER_42'); process.exit(1)\""}}),
                encoding="utf-8",
            )
            r_t1 = run_tool([resolve_bash(), t1_script, tmp])
            self.assertNotEqual(r_t1.returncode, 0)
            self.assertIn("BOOM_MARKER_42", r_t1.stdout)
            self.assertIn("- [ ] Tier 1: Done Local Quality Gates: FAILED", r_t1.stdout)

        # 7. CDP visual scripts syntax + pickEphemeralPort + pt.py doctor & schema/feedback-bucket parity
        for js_name in ("_cdp_helper.js", "check_ui_bundle.js", "audit_ui_page.js", "assert_runtime_geometry.js", "sanitize_browser_session.js"):
            self.assertEqual(run_tool(["node", "--check", str(SKILL_ROOT / "scripts" / "visual" / js_name)]).returncode, 0, js_name)
        helper_js = str(SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js")
        r_port = run_tool(["node", "-e", f"const {{ pickEphemeralPort }} = require({json.dumps(helper_js)}); pickEphemeralPort().then(p => {{ if (p > 1024) console.log(p); else process.exit(1); }});"])
        self.assertEqual(r_port.returncode, 0, r_port.stderr)

        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        r_doc = run_tool([sys.executable, pt, "doctor", "--json"])
        self.assertEqual(r_doc.returncode, 0, r_doc.stdout + r_doc.stderr)
        doc_payload = json.loads(r_doc.stdout)
        self.assertIn(doc_payload["verdict"], ("PASS", "PASS_WITH_WARNINGS"))
        self.assertEqual(len(set(doc_payload["versions"].values())), 1)

        # Schema enums & unified 5 feedback buckets contract
        audit_schema = json.loads((SKILL_ROOT / "schemas" / "audit_receipt.schema.json").read_text(encoding="utf-8"))
        self.assertIn("PASS_WITH_WARNINGS", audit_schema["properties"]["summary"]["properties"]["verdict"]["enum"])
        fb_schema = json.loads((SKILL_ROOT / "schemas" / "feedback_ledger.schema.json").read_text(encoding="utf-8"))
        expected_buckets = ["Defect in Scope", "Scope Change", "Precondition Mismatch", "Question", "Duplicate"]
        self.assertEqual(fb_schema["properties"]["items"]["items"]["properties"]["classification"]["enum"], expected_buckets)
        triage_txt = (SKILL_ROOT / "scripts" / "governance" / "triage_feedback.py").read_text(encoding="utf-8")
        delta_txt = (SKILL_ROOT / "resources" / "templates" / "delta" / "template_delta_plan.md").read_text(encoding="utf-8")
        for b in expected_buckets:
            self.assertIn(b, triage_txt)
            self.assertIn(b, delta_txt)

    def test_base_worktree_diff_and_pr_review_parity_scan(self):
        dq_script = str(SKILL_ROOT / "scripts" / "security" / "audit_diff_quality.py")
        t1_script = str(SKILL_ROOT / "scripts" / "runners" / "verify_tier1.sh")
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        with tempfile.TemporaryDirectory(prefix="pt_test_parity_") as tmp:
            repo = Path(tmp) / "app"
            repo.mkdir()
            env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "qa.test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "QA Tester"], cwd=repo, check=True)
            (repo / "auth.js").write_text("export function ok(req) { requireAuth(req); return true; }\n", encoding="utf-8")
            (repo / "package.json").write_text(json.dumps({"name": "demo", "scripts": {}}), encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

            # Committed branch change introducing SQL_INTERPOLATION (previously missed without --base)
            # AND removing requireAuth (caught by pr-code-review extra static parity scan)
            subprocess.run(["git", "checkout", "-b", "PARITY-1"], cwd=repo, check=True, capture_output=True)
            (repo / "auth.js").write_text("export function ok(req) { return true; }\n", encoding="utf-8")
            (repo / "handler.py").write_text(
                "def get_user(uid):\n    return f\"SELECT id FROM users WHERE id = {uid}\"\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "feat: bad changes"], cwd=repo, check=True, capture_output=True)

            # 1. audit_diff_quality.py --base main --include-worktree catches committed change
            r_dq = run_tool([sys.executable, dq_script, str(repo), "--base", "main", "--include-worktree"])
            self.assertNotEqual(r_dq.returncode, 0)
            self.assertIn("SQL_INTERPOLATION", r_dq.stdout)

            # 2. verify_tier1.sh auto-detects base `main` and catches committed SQL_INTERPOLATION
            r_t1 = run_tool([resolve_bash(), t1_script, str(repo)])
            self.assertNotEqual(r_t1.returncode, 0)
            self.assertIn("SQL_INTERPOLATION", r_t1.stdout)

            # 3. Also catches uncommitted dirty edit on top of branch commit
            (repo / "extra.py").write_text(
                "def bad2(x):\n    return f\"DELETE FROM users WHERE id = {x}\"\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "extra.py"], cwd=repo, check=True)
            r_dq2 = run_tool([sys.executable, dq_script, str(repo), "--base", "main", "--include-worktree"])
            self.assertIn("extra.py", r_dq2.stdout)
            self.assertIn("handler.py", r_dq2.stdout)

            # 4. pt.py check-local runs PR-Review Parity Static Scan when sibling pr-code-review exists
            init_r = subprocess.run([sys.executable, pt, "init", "PARITY-1", "--repo", str(repo)], env=env, text=True, capture_output=True)
            self.assertEqual(init_r.returncode, 0, init_r.stderr)
            r_loc = subprocess.run([sys.executable, pt, "check-local", "PARITY-1", "--repo", str(repo)], env=env, text=True, capture_output=True)
            self.assertNotEqual(r_loc.returncode, 0)
            if (SKILL_ROOT.parent / "pr-code-review" / "scripts" / "diff_risk_audit.py").is_file():
                self.assertIn("PR-REVIEW PARITY STATIC SCAN", r_loc.stdout)
                self.assertIn("REMOVED_AUTH_OR_ROLE_GUARD", r_loc.stdout)
                t_dirs = list((repo / "tasks").glob("PARITY-1*"))
                self.assertTrue(t_dirs)
                receipt_path = t_dirs[0] / "evidence" / ".probes" / "pr_review_parity_receipt.json"
                self.assertTrue(receipt_path.is_file())
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                self.assertGreaterEqual(receipt["critical_count"], 1)

    def test_field_history_upgrades_tmp_profile_verdicts_feedback_and_preflight(self):
        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        audit = str(SKILL_ROOT / "scripts" / "governance" / "audit_task_health.py")
        helper = str(SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js")
        blast = str(SKILL_ROOT / "scripts" / "security" / "audit_blast_radius.py")
        t1_script = str(SKILL_ROOT / "scripts" / "runners" / "verify_tier1.sh")
        env = {**os.environ, "PT_DISABLE_ARCHIVE": "1"}

        # 1. P0.1 & P1.1: _cdp_helper protects persistent .browser/profile from clearBrowserCookies and extracts console stack URLs
        js_probe = (
            f"const h = require({json.dumps(helper)}); "
            "const methods = []; "
            "const fakeSend = async (m, p) => { methods.push(m); if (m === 'Network.getAllCookies') return { cookies: [{ name: 'preview_theme_id', domain: 'shop.test', path: '/' }, { name: 'b2b_auth', domain: 'shop.test', path: '/' }] }; return { result: {} }; }; "
            "(async () => { "
            "  await h.purgePreviewSession(fakeSend, 'https://shop.test', { isPersistent: true }); "
            "  if (methods.includes('Network.clearBrowserCookies')) { console.error('persistent profile wiped!', methods); process.exit(1); } "
            "  if (!methods.includes('Network.deleteCookies')) { console.error('preview cookie not deleted!', methods); process.exit(1); } "
            "  const u = h.extractStackUrl({ callFrames: [{ url: '' }, { url: 'https://cdn.laybuy.com/widget.js' }] }); "
            "  if (u !== 'https://cdn.laybuy.com/widget.js' || h.classifyErrorSource(u, 'https://jamiekay.com/products/x') !== 'third-party') { process.exit(1); } "
            "})();"
        )
        r_js = run_tool(["node", "-e", js_probe])
        self.assertEqual(r_js.returncode, 0, r_js.stderr)

        with tempfile.TemporaryDirectory(prefix="pt_test_upgrades_") as tmp:
            ws = Path(tmp) / "workspace"
            subrepo = ws / "storefront-shopify"
            subrepo.mkdir(parents=True)
            subprocess.run(["git", "init", "-q", "-b", "staging"], cwd=subrepo, check=True)
            subprocess.run(["git", "config", "user.email", "qa.test@example.com"], cwd=subrepo, check=True)
            subprocess.run(["git", "config", "user.name", "QA Tester"], cwd=subrepo, check=True)
            (subrepo / "package.json").write_text(
                json.dumps({"name": "storefront", "scripts": {"build:production": "node -e \"process.exit(0)\""}}),
                encoding="utf-8",
            )
            (subrepo / "node_modules").mkdir()
            (subrepo / "sections").mkdir()
            (subrepo / "sections" / "hero.liquid").write_text("<div>{{ section.settings.title }}</div>\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=subrepo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "staging base"], cwd=subrepo, check=True)

            # 2. P0.2 + P1.1 + P1.2: Verdict parser (`**Verdict**: \`...\``), .mjs flow hygiene, PENDING HUMAN CHECK GATE_VERIFIED,
            #    bidirectional 01<->03 check, handover --dry-run, and auto-sync 01 Status on pt.py handover
            tdir = ws / "tasks" / "UPG-101"
            (tdir / "evidence" / ".probes").mkdir(parents=True)
            (tdir / "evidence" / "screenshots").mkdir(parents=True)
            (tdir / "evidence" / "sync").mkdir(parents=True)
            (tdir / "evidence" / ".probes" / "ux_flow_cart.mjs").write_text("export default async () => [];\n", encoding="utf-8")
            (tdir / "evidence" / ".probes" / "blast_radius_receipt.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
            (tdir / "evidence" / ".probes" / "ui_audit_r1_ui.json").write_text('{"summary":{"verdict":"PASS"}}', encoding="utf-8")
            (tdir / "evidence" / ".probes" / "remote_receipt.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
            (tdir / "evidence" / "screenshots" / "r1_ui_1440.png").write_bytes(b"png")

            (tdir / "01_requirement.md").write_text(
                "# [UPG-101] Upgrade Test\n- **Target Project/Folder**: `storefront-shopify`\n- **Status**: READY — PENDING HUMAN CHECK\n",
                encoding="utf-8",
            )
            (tdir / "02_analysis_and_estimation.md").write_text(
                "# Analysis\n- **Execution Profile**: `BUILD`\n- **Expected Branch**: `UPG-101`\n- **Base Branch**: `staging`\n"
                "- **Dev ET (Remaining)**: `2.5h`\n\n## 2. Expected File Changes\n- `sections/hero.liquid`\n\n"
                "## 7. Delta Plan — Feedback Round 2\n- Addressed `comment_9001` (`Defect in Scope`).\n",
                encoding="utf-8",
            )
            (tdir / "03_verification_and_handover.md").write_text(
                "# Verification\n"
                "- **Verdict**: `READY — PENDING HUMAN CHECK`\n"
                "- [x] **Tier 1**: PASS\n"
                "- [x] **AC 1**: PASS — verified ([shot](evidence/screenshots/r1_ui_1440.png))\n\n"
                "## 5. QA & Stakeholder Handover Comment\n"
                "### Option B: Final QA & Client Handover\n"
                "Hi @QA_Team,\n\nThis task is ready for QA on Staging (`https://store.example.com/collections/new`).\n\n"
                "**Test Scenarios & Steps:**\n- **Scenario 1**:\n  - Link: https://store.example.com/collections/new\n  - Step 1: Open page.\n  - Expected: Hero renders cleanly.\n",
                encoding="utf-8",
            )

            # PENDING HUMAN CHECK with 0 gaps -> GATE_VERIFIED and exit 0 in both --json and text mode
            r_h1 = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertEqual(r_h1.returncode, 0, r_h1.stdout + r_h1.stderr)
            self.assertEqual(json.loads(r_h1.stdout)["readiness"], "GATE_VERIFIED")

            # Upgrade 03 to READY / PASS (with internal backticks) while leaving 01 stale at IN PROGRESS
            (tdir / "01_requirement.md").write_text(
                "# [UPG-101] Upgrade Test\n- **Target Project/Folder**: `storefront-shopify`\n- **Status**: IN PROGRESS\n",
                encoding="utf-8",
            )
            (tdir / "03_verification_and_handover.md").write_text(
                (tdir / "03_verification_and_handover.md").read_text(encoding="utf-8").replace(
                    "- **Verdict**: `READY — PENDING HUMAN CHECK`",
                    "- **Verdict**: `READY / PASS (Verified `UPG-101` on UAT)`",
                ),
                encoding="utf-8",
            )
            # Raw audit_task_health catches 01=IN PROGRESS vs 03=READY / PASS mismatch
            r_mismatch = run_tool([sys.executable, audit, str(tdir), "--json"])
            self.assertNotEqual(r_mismatch.returncode, 0)
            self.assertIn("Status Mismatch", "\n".join(json.loads(r_mismatch.stdout)["gaps"]))

            # pt.py handover --dry-run stays read-only (does NOT mutate 01 or export handover.md)
            r_dry = subprocess.run([sys.executable, pt, "handover", str(tdir), "--dry-run"], env=env, text=True, capture_output=True)
            self.assertNotEqual(r_dry.returncode, 0)
            self.assertIn("IN PROGRESS", (tdir / "01_requirement.md").read_text(encoding="utf-8"))
            self.assertFalse((tdir / "evidence" / "changelog" / "handover.md").exists())

            # pt.py handover (normal) auto-syncs 01 Status -> COMPLETED, passes health + lint, and exports handover.md
            r_ho = subprocess.run([sys.executable, pt, "handover", str(tdir)], env=env, text=True, capture_output=True)
            self.assertEqual(r_ho.returncode, 0, r_ho.stdout + r_ho.stderr)
            self.assertIn("- **Status**: COMPLETED", (tdir / "01_requirement.md").read_text(encoding="utf-8"))
            self.assertTrue((tdir / "evidence" / "changelog" / "handover.md").is_file())

            # 3. P0.3: task-sync feedback_ledger.json triage + --resolve via pt.py feedback
            fl_path = tdir / "evidence" / "sync" / "feedback_ledger.json"
            fl_path.write_text(
                json.dumps({
                    "task_key": "UPG-101",
                    "items": [
                        {"id": "comment_9001", "type": "comment", "author": "QA", "body_preview": "Button misaligned on 375px", "status": "pending", "triage_bucket": None, "addressed_in_round": None},
                        {"id": "att_9002", "type": "attachment_added", "filename": "bug.png", "status": "pending", "triage_bucket": None, "addressed_in_round": None},
                        {"id": "desc_9003", "type": "description_change", "status": "pending", "triage_bucket": None, "addressed_in_round": None},
                    ],
                }),
                encoding="utf-8",
            )
            r_fb_view = subprocess.run([sys.executable, pt, "feedback", str(tdir), "--json"], env=env, text=True, capture_output=True)
            self.assertEqual(r_fb_view.returncode, 0, r_fb_view.stderr)
            fb_info = json.loads(r_fb_view.stdout)
            self.assertEqual(fb_info["pending_comments"], 1)
            self.assertEqual(fb_info["pending_attachments"], 1)
            self.assertEqual(fb_info["pending_description_changes"], 1)

            r_fb_res = subprocess.run(
                [sys.executable, pt, "feedback", str(tdir), "--resolve", "all", "--bucket", "defect", "--round", "2", "--criteria", "AC 1", "--json"],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(r_fb_res.returncode, 0, r_fb_res.stderr)
            updated_fl = json.loads(fl_path.read_text(encoding="utf-8"))
            self.assertTrue(all(it["status"] == "addressed" and it["triage_bucket"] == "Defect in Scope" and it["addressed_in_round"] == "2" for it in updated_fl["items"]))

            # 4. P1.2 & P1.3: pt.py preflight resolves multi-repo subproject; verify_tier1 runs build:production; blast_radius ignores node_modules
            r_pf = subprocess.run([sys.executable, pt, "preflight", str(tdir)], cwd=ws, env=env, text=True, capture_output=True)
            self.assertEqual(r_pf.returncode, 0, r_pf.stdout + r_pf.stderr)
            self.assertIn("Expected branch: UPG-101", r_pf.stdout)

            (subrepo / "node_modules" / " stray.txt").write_text("ignored\n", encoding="utf-8")
            r_br = run_tool([sys.executable, blast, str(tdir), str(subrepo)])
            self.assertEqual(r_br.returncode, 0, r_br.stdout + r_br.stderr)

            r_t1 = run_tool([resolve_bash(), t1_script, str(subrepo)])
            self.assertEqual(r_t1.returncode, 0, r_t1.stdout + r_t1.stderr)
            self.assertIn("build:production", r_t1.stdout)

            # 5. P2.1: pt.py stats handles same-project batch sprint (>=6 tasks), qualified/backticked ET, and reopen count
            fake_brain = Path(tmp) / "brain"
            log_dir = fake_brain / "conv-batch-1" / ".system_generated" / "logs"
            log_dir.mkdir(parents=True)
            tx_chunks = [f"tasks/UPG-10{i}/02_analysis_and_estimation.md " * (12 if i == 1 else 6) for i in range(1, 8)]
            (log_dir / "transcript.jsonl").write_text("\n".join(tx_chunks) + "\n" + ("x" * 20480), encoding="utf-8")
            for extra_i in range(2, 7):
                edir = ws / "tasks" / f"UPG-10{extra_i}"
                edir.mkdir(parents=True)
                (edir / "01_requirement.md").write_text("- **Status**: IN PROGRESS\n", encoding="utf-8")
                (edir / "02_analysis_and_estimation.md").write_text(
                    "- **Execution Profile**: BUILD\n- Technical Investigation & Solution Analysis: 0.5h\n- Implementation: 1.0h\n- Dev Self-Test: 0.5h\n",
                    encoding="utf-8",
                )
            r_stats = subprocess.run(
                [sys.executable, pt, "stats", "--repo", str(ws), "--brain-dir", str(fake_brain), "--days", "7", "--json"],
                env=env, text=True, capture_output=True,
            )
            self.assertEqual(r_stats.returncode, 0, r_stats.stderr)
            st_json = json.loads(r_stats.stdout)
            st_map = {t["task"]: t for t in st_json["tasks"]}
            self.assertEqual(st_map["UPG-101"]["et_hr"], 2.5)
            self.assertGreater(st_map["UPG-101"]["transcript_kb"], 0.0, "Batch sprint session must not drop TxKB to 0")
            self.assertGreaterEqual(st_map["UPG-101"]["reopen_defects"], 1)
            self.assertEqual(st_map["UPG-102"]["et_hr"], 2.0, "3-heading breakdown fallback must sum to 2.0h")

    def test_repo_browser_session_core_integration_and_doctor_drift(self):
        import http.server
        import threading

        pt = str(SKILL_ROOT / "scripts" / "pt.py")
        helper = str(SKILL_ROOT / "scripts" / "visual" / "_cdp_helper.js")
        bundle = str(SKILL_ROOT / "scripts" / "visual" / "check_ui_bundle.js")

        # 1. _cdp_helper: selectPrimaryTarget skips devtools/chrome/extension; loadRepoBrowserCore loads & degrades cleanly
        js_check = (
            f"const h = require({json.dumps(helper)}); "
            "(async () => { "
            "  const picked = h.selectPrimaryTarget([ "
            "    { type: 'page', url: 'devtools://devtools/bundled/inspector.html' }, "
            "    { type: 'page', url: 'chrome-extension://abc/popup.html' }, "
            "    { type: 'page', url: 'chrome://settings/' }, "
            "    { type: 'page', url: 'https://store.example.com/' }, "
            "  ]); "
            "  if (!picked || picked.url !== 'https://store.example.com/') process.exit(2); "
            "  const orig = process.env.REPO_BROWSER_SKILL_DIR; "
            "  process.env.REPO_BROWSER_SKILL_DIR = '/nonexistent/rbs-path-check'; "
            "  const missing = await h.loadRepoBrowserCore('/tmp', { noCache: true }); "
            "  if (orig === undefined) delete process.env.REPO_BROWSER_SKILL_DIR; else process.env.REPO_BROWSER_SKILL_DIR = orig; "
            "  const loaded = await h.loadRepoBrowserCore(process.cwd(), { noCache: true }); "
            "  if (loaded && typeof loaded.core.captureA11ySnapshot !== 'function') process.exit(3); "
            "  console.log(JSON.stringify({ loaded: Boolean(loaded) })); "
            "})();"
        )
        r_js = run_tool(["node", "-e", js_check])
        self.assertEqual(r_js.returncode, 0, r_js.stderr)
        # Ensure setViewport sends dontSetVisibleSize: true
        self.assertIn("dontSetVisibleSize: true", Path(helper).read_text(encoding="utf-8"))
        self.assertIn("setFocusEmulationEnabled", Path(helper).read_text(encoding="utf-8"))

        # 2. pt.py doctor detects chrome.sh drift against repo-browser-session template
        rbs_sibling = SKILL_ROOT.parent / "repo-browser-session"
        if (rbs_sibling / "scripts" / "core.mjs").is_file():
            with tempfile.TemporaryDirectory(prefix="pt_test_drift_") as tmp:
                repo = Path(tmp)
                (repo / ".browser" / "bin").mkdir(parents=True)
                (repo / ".browser" / "bin" / "chrome.sh").write_text("#!/bin/sh\necho old\n", encoding="utf-8")
                r_doc = subprocess.run([sys.executable, pt, "doctor", "--json"], cwd=repo, text=True, capture_output=True)
                self.assertEqual(r_doc.returncode, 0, r_doc.stderr)
                checks = {c["name"]: c for c in json.loads(r_doc.stdout)["checks"]}
                self.assertIn("repo_browser_session", checks)
                self.assertFalse(checks["repo_browser_session"]["ok"])
                self.assertIn("OUTDATED", checks["repo_browser_session"]["detail"])

                # 3. Cross-repo zero-Playwright E2E: check_ui_bundle.js --snapshot --annotate + click:@e1 + occlusion + /password gate
                chrome_bin = next(
                    (c for c in [os.environ.get("CHROME_BIN", ""), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"] if c and os.path.exists(c)),
                    None,
                )
                if chrome_bin:
                    fixture_html = (
                        "<!doctype html><html><head><meta charset='utf-8'><title>PT+RBS E2E</title>"
                        "<style>body{margin:0}#wrap{position:relative;width:160px;height:44px}#covered{width:160px;height:44px}#banner{position:absolute;inset:0;background:rgba(200,0,0,.4)}</style>"
                        "</head><body><button id='go'>Add Item</button><div id='sh'></div>"
                        "<div id='wrap'><button id='covered'>Covered</button><div id='banner'>Banner</div></div>"
                        "<script>document.getElementById('sh').attachShadow({mode:'open'}).innerHTML='<button>ShadowBtn</button>';"
                        "document.getElementById('go').addEventListener('click',()=>{const b=document.createElement('button');b.textContent='Added';document.body.appendChild(b);});</script></body></html>"
                    )
                    pw_html = "<!doctype html><html><head><title>Store Password</title></head><body><form action='/password'><input type='password' id='password' name='password'></form><script>window.Shopify={};</script></body></html>"

                    class Handler(http.server.BaseHTTPRequestHandler):
                        def do_GET(self):
                            body = pw_html if self.path.startswith("/password") else fixture_html
                            self.send_response(200)
                            self.send_header("Content-Type", "text/html; charset=utf-8")
                            self.end_headers()
                            self.wfile.write(body.encode("utf-8"))
                        def log_message(self, *args):
                            pass

                    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                    port = httpd.server_address[1]
                    t = threading.Thread(target=httpd.serve_forever, daemon=True)
                    t.start()
                    e2e_repo = Path(tmp) / "e2e_repo"
                    e2e_repo.mkdir(parents=True)
                    subprocess.run(["git", "init", "-q"], cwd=e2e_repo, check=True)
                    scaffold_sh = str(rbs_sibling / "scripts" / "scaffold-browser-session.sh")
                    subprocess.run(
                        [resolve_bash(), scaffold_sh, str(e2e_repo), "--headless", "--url", f"http://127.0.0.1:{port}/", "--chrome", chrome_bin],
                        check=True,
                        capture_output=True,
                    )
                    chrome_sh = str(e2e_repo / ".browser" / "bin" / "chrome.sh")
                    try:
                        shots = e2e_repo / "shots"
                        audit_ok = e2e_repo / "audit_ok.json"
                        r_ok = run_tool([
                            "node", bundle, f"http://127.0.0.1:{port}/",
                            "--repo", str(e2e_repo), "--single-load", "--viewport", "1440",
                            "--skip-probe", "--snapshot", "--annotate",
                            "--shots-dir", str(shots), "--audit-out", str(audit_ok),
                        ])
                        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
                        data = json.loads(audit_ok.read_text(encoding="utf-8"))
                        snap_text = data["contexts"]["single_1440"]["snapshot"]["text"]
                        self.assertIn("ShadowBtn", snap_text)
                        self.assertTrue(any(shots.glob("*.png")))

                        # Occlusion check via check_ui_bundle --action click:#covered
                        r_occ = run_tool([
                            "node", bundle, f"http://127.0.0.1:{port}/",
                            "--repo", str(e2e_repo), "--single-load", "--viewport", "1440",
                            "--skip-probe", "--action", "click:#covered",
                        ])
                        self.assertNotEqual(r_occ.returncode, 0)
                        self.assertIn("banner", (r_occ.stdout + r_occ.stderr).lower())

                        # /password gate fail-fast NEEDS_MANUAL_ACTION (exit 2)
                        audit_pw = e2e_repo / "audit_pw.json"
                        r_pw = run_tool([
                            "node", bundle, f"http://127.0.0.1:{port}/password",
                            "--repo", str(e2e_repo), "--single-load", "--viewport", "1440",
                            "--skip-probe", "--audit-out", str(audit_pw),
                        ])
                        self.assertEqual(r_pw.returncode, 2, r_pw.stdout + r_pw.stderr)
                        self.assertIn("NEEDS_MANUAL_ACTION", r_pw.stderr)
                        self.assertEqual(json.loads(audit_pw.read_text(encoding="utf-8"))["reason"], "SHOPIFY_STOREFRONT_PASSWORD")
                    finally:
                        subprocess.run([chrome_sh, "stop"], cwd=e2e_repo, capture_output=True)
                        httpd.shutdown()
                        httpd.server_close()


if __name__ == "__main__":
    unittest.main()
