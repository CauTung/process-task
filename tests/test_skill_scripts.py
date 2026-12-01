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
        self.assertLess(size, 18000, f"SKILL.md ({size}B) should stay compact (<18KB)")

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
            (tdir / "evidence" / "probes").mkdir(parents=True)
            (tdir / "evidence" / "screenshots" / "r1_ac1.png").write_bytes(b"png")
            (tdir / "evidence" / "probes" / "ui_audit_r1_ac1.json").write_text('{"overall":"PASS"}', encoding="utf-8")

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
            good_hbs = Path(tmp) / "good.html"
            good_hbs.write_text("{{# if currency}}<p>AUD</p>{{/if}}\n", encoding="utf-8")

            linter = str(SKILL_ROOT / "scripts" / "syntax" / "lint_template_syntax.py")
            self.assertEqual(run_tool([sys.executable, linter, str(good_liq)]).returncode, 0)
            self.assertEqual(run_tool([sys.executable, linter, str(good_hbs)]).returncode, 0)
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
            (tdir / "evidence" / "probes").mkdir(parents=True)
            rdir.mkdir()
            flow_file = tdir / "evidence" / "probes" / "ux_flow_demo.js"
            flow_file.write_text("module.exports = async () => [];", encoding="utf-8")
            resolved = pt_mod.resolve_task_or_repo_file("evidence/probes/ux_flow_demo.js", str(tdir), str(rdir))
            self.assertEqual(Path(resolved).resolve(), flow_file.resolve())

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
                self.assertTrue((Path(tmp) / "tasks" / "API-1" / "evidence" / "probes" / "api_receipt_default.json").exists())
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
            receipts = list((ws / "tasks" / "PERF-1" / "evidence" / "probes").glob("perf_receipt_*.json"))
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


if __name__ == "__main__":
    unittest.main()
