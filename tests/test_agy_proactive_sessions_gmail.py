#!/usr/bin/env python3
"""
Role: Clean-Room Unit & Integration Test Suite for `plugins/agy-proactive/` (Session Completeness + Opt-In Action-Only Gmail).
Purpose: Hermetically verifies the opt-in Antigravity Proactive Inbox plugin:
  - Gmail MCP additive tools (`gmail_thread`, `gmail_draft`, header sanitization, <=64-char names).
  - Editorial gate (`proactive_editorial_gate.py`): opt-in Gmail connector default-off (0 Gmail items),
    strict informational vs action_required classification (FYI, newsletters, receipts, status digests,
    and pure thank-yous dropped; actionType + actionSummary + deadlineHint extracted both deterministically
    and via packed `PublicDecisionClient` `noul` + `choice` loopback mock), internal session completeness
    auditing (`kind: "incomplete_task"`, auto-retire on `complete: true`/archived), SHA-256 delta hash,
    and 4h idle sleep / 7d auto-pause.
  - Observational `Stop` hook (`proactive_session_auditor.py`) + `run_hook_safe.sh stop_open`: detects
    all 4 incompleteness classes (failing command, unverified code edit, unresolved stubs in args &
    bounded disk read, deferred caveats), skips proactive_bg/subagent/critic/canceled turns, appends
    atomic JSONL audits, auto-retires on `complete: true`, and always emits non-blocking `allow`.
  - Fail-closed `PreToolUse` command guard (`proactive_guard.py`) + `agent_stop_black_hat_gate.py`
    background tag bypass.
  - Control-plane MCP (`proactive_ctl_mcp.py`, including `proactive_settings` and default-off Gmail)
    and Node.js `proactive-engine` sidecar E2E (default-off = 0 Gmail calls, opt-in action-only Gmail,
    incomplete session card + auto-retire, sandbox host scoping with zero repo paths, HTML geometry
    audit `issueCount == 0`, and `install.sh` self-contained bundle materialization).
How It Is Used: Executed via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest tests/test_agy_proactive_sessions_gmail.py -v`.
"""

import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from typing import Any, Dict, Optional

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
for _p in (REPO_ROOT, SRC_DIR, os.path.join(SRC_DIR, "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from autonomy_engine.proactive_editorial_gate import (  # noqa: E402
    compute_signal_fingerprint,
    correlate_and_score_candidates,
    evaluate_presence_sleep,
    render_preferences_markdown,
    run_self_test as run_editorial_self_test,
)
from autonomy_engine.public_decision_client import PublicDecisionClient  # noqa: E402
from hooks.agent_stop_black_hat_gate import evaluate as evaluate_stop_gate  # noqa: E402
from hooks.proactive_guard import (  # noqa: E402
    evaluate_proactive_pre_tool_use,
    format_hook_output,
    run_self_test as run_guard_self_test,
)
from hooks.proactive_session_auditor import (  # noqa: E402
    audit_turn_completeness,
    handle_stop_payload,
    run_self_test as run_auditor_self_test,
)
from playwright_scraper.audit_web_ui_geometry import audit_file as audit_html_file  # noqa: E402


class _MockDecisionServer:
    """Loopback HTTP server mocking `/v1beta/decisions` for both `noul` and `choice` questions."""

    def __init__(
        self,
        probs: Dict[str, float],
        choices: Optional[Dict[str, str]] = None,
    ) -> None:
        self.probs = probs
        self.choices = choices or {}
        self.calls = 0
        self.last_questions: Dict[str, Any] = {}
        outer = self

        class _H(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                body = json.loads(raw) if raw.strip() else {}
                outer.calls += 1
                questions = body.get("questions") or {}
                outer.last_questions = questions
                answers = {}
                for qid, qspec in questions.items():
                    qtype = str((qspec or {}).get("type") or "noul").lower()
                    if qtype == "choice":
                        sel = outer.choices.get(qid, "reply")
                        answers[qid] = {"type": "choice", "top_option": sel, "confidence": 0.92}
                    else:
                        p = outer.probs.get(qid, 0.85)
                        answers[qid] = {"type": "noul", "probability": p, "confidence": 0.95}
                payload = json.dumps({"answers": answers}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self._srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
        self.base_url = f"http://127.0.0.1:{self._srv.server_address[1]}/v1beta/decisions"
        self._thr = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def __enter__(self) -> "_MockDecisionServer":
        self._thr.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self._srv.shutdown()
        self._srv.server_close()


class TestAgyProactiveSessionsGmail(unittest.TestCase):
    def test_01_gmail_mcp_thread_and_reversible_draft_tools(self):
        """Verifies `gmail_thread` and `gmail_draft` schemas, <=64-char names, and header sanitization."""
        node_probe = (
            "const m = require('./src/mcp_google_workspace/index.js');"
            "const names = m.TOOL_SPECS.map(t => t.name);"
            "const raw = Buffer.from(m.makeEmail('alice@example.com\\r\\nBcc: evil@x.com', 'Re: Hello\\nInject', 'Body', {inReplyTo: '<id@example.com>', plainText: true}), 'base64').toString('utf8');"
            "console.log(JSON.stringify({names, maxLen: Math.max(...names.map(n => n.length)), raw}));"
        )
        res = subprocess.run(
            ["node", "-e", node_probe],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(res.stdout)
        self.assertIn("gmail_thread", data["names"])
        self.assertIn("gmail_draft", data["names"])
        self.assertLessEqual(data["maxLen"], 64)
        self.assertIn("In-Reply-To: <id@example.com>", data["raw"])
        self.assertIn("References: <id@example.com>", data["raw"])
        self.assertNotIn("\r\nBcc:", data["raw"])

    def test_02_opt_in_action_only_gmail_and_decision_api(self):
        """Verifies default-off Gmail, informational email dropping, actionType/actionSummary/deadlineHint, and packed Decision API."""
        self.assertEqual(run_editorial_self_test()["verdict"], "PASS")
        now = 1_765_000_000_000.0
        sessions = [
            {
                "id": "sess-1",
                "annotations": {"title": "Quarterly Cloud Budget Review", "archived": False},
                "state": {"runState": "RUN_STATE_IDLE", "updateTime": "2025-12-06T00:00:00Z"},
                "metadata": {"tags": ["needs_review"]},
            }
        ]
        gmail_unread = [
            {
                "id": "m1",
                "threadId": "t1",
                "from": "cfo@example.com",
                "subject": "Quarterly Cloud Budget Review approval needed",
                "snippet": "Please approve the Q4 numbers by EOD.",
            },
            {
                "id": "m2",
                "threadId": "t2",
                "from": "pm@example.com",
                "subject": "FYI: Weekly engineering status digest",
                "snippet": "Just sharing updates from the sprint, no action needed.",
            },
            {
                "id": "m3",
                "threadId": "t3",
                "from": "billing@example.com",
                "subject": "Payment receipt for invoice #882",
                "snippet": "Your payment receipt is attached.",
            },
            {
                "id": "m4",
                "threadId": "t4",
                "from": "teammate@example.com",
                "subject": "Re: Onboarding docs",
                "snippet": "Thanks!",
            },
            {
                "id": "m5",
                "threadId": "t5",
                "from": "sam@example.com",
                "subject": "Already replied",
                "snippet": "Can you confirm?",
            },
        ]
        gmail_sent = [{"id": "s5", "threadId": "t5"}]

        # 1. Default gmail_connector_enabled=False emits ZERO Gmail items
        out_off = correlate_and_score_candidates(
            sessions,
            gmail_unread,
            gmail_sent,
            render_preferences_markdown("- Focus: budget review", ""),
            now_ms=now,
            env={"AGY_DECISION_MODE": "off"},
        )
        self.assertFalse(out_off["gmail_connector_enabled"])
        self.assertEqual([x["id"] for x in out_off["ready"] if x["source"] == "gmail"], [])

        # 2. Deterministic mode with gmail_connector_enabled=True drops all informational emails
        out_det = correlate_and_score_candidates(
            sessions,
            gmail_unread,
            gmail_sent,
            render_preferences_markdown("- Focus: budget review", ""),
            gmail_connector_enabled=True,
            now_ms=now,
            env={"AGY_DECISION_MODE": "off"},
        )
        det_ids = [x["id"] for x in out_det["ready"]]
        self.assertIn("gmail:t1", det_ids)
        for info_id in ("gmail:t2", "gmail:t3", "gmail:t4", "gmail:t5"):
            self.assertNotIn(info_id, det_ids)
        g1 = next(x for x in out_det["ready"] if x["id"] == "gmail:t1")
        self.assertEqual(g1["actionType"], "approve")
        self.assertTrue(len(g1["actionSummary"]) > 10)
        self.assertIn("eod", g1["deadlineHint"].lower())
        self.assertEqual(g1["relatedConversationId"], "sess-1")
        self.assertIn("t5", out_det["auto_retired_threads"])

        # Fingerprint changes when gmail_connector_enabled toggles
        fp_off = compute_signal_fingerprint(sessions, gmail_unread, gmail_sent, gmail_connector_enabled=False)
        fp_on = compute_signal_fingerprint(sessions, gmail_unread, gmail_sent, gmail_connector_enabled=True)
        self.assertNotEqual(fp_off, fp_on)

        self.assertTrue(evaluate_presence_sleep(now - 30 * 60 * 1000, now_ms=now)["should_scan"])
        self.assertFalse(evaluate_presence_sleep(now - 5 * 3600 * 1000, now_ms=now)["should_scan"])
        self.assertEqual(evaluate_presence_sleep(now - 8 * 24 * 3600 * 1000, now_ms=now)["state"], "auto_paused_7d")

        # 3. Opt-in PublicDecisionClient refines action_required vs informational (`noul`) + `actionType` (`choice`)
        with _MockDecisionServer(
            probs={"c0": 0.96, "c1": 0.08, "c2": 0.05, "c3": 0.04, "c4": 0.90},
            choices={"c0_type": "decide"},
        ) as srv, tempfile.TemporaryDirectory() as tmp:
            client = PublicDecisionClient(api_key="test-key", mode="live", base_url=srv.base_url, cache_dir=tmp)
            out = correlate_and_score_candidates(
                sessions,
                gmail_unread,
                gmail_sent,
                render_preferences_markdown("- Focus: budget review", ""),
                gmail_connector_enabled=True,
                allow_gmail_drafts=True,
                now_ms=now,
                client=client,
            )
            self.assertEqual(srv.calls, 1)
            self.assertEqual(out["gate_mode"], "decision_api:live")
            self.assertIn("c0_type", srv.last_questions)
            self.assertEqual(srv.last_questions["c0_type"]["type"], "choice")
            ready_ids = [x["id"] for x in out["ready"]]
            self.assertIn("gmail:t1", ready_ids)
            self.assertNotIn("gmail:t2", ready_ids)
            self.assertNotIn("gmail:t3", ready_ids)
            self.assertNotIn("gmail:t4", ready_ids)
            g1_api = next(x for x in out["ready"] if x["id"] == "gmail:t1")
            self.assertEqual(g1_api["actionType"], "decide")
            self.assertTrue(g1_api["actionSummary"].startswith("Decide"))

    def test_03_session_auditor_4_gap_classes_auto_retire_and_allow_contract(self):
        """Verifies proactive_session_auditor.py catches all 4 gap classes, auto-retires on complete:true, and always allows."""
        self.assertEqual(run_auditor_self_test()["verdict"], "PASS")

        with tempfile.TemporaryDirectory(prefix="agy_auditor_unit_") as tmp:
            tdir = pathlib.Path(tmp)
            env = {"PLUGIN_DATA": str(tdir), "AGY_DECISION_MODE": "off"}

            # Write a real edited file with a stub marker only on disk (tests bounded disk check)
            disk_file = tdir / "service.py"
            fixme_marker = "FIX" + "ME"
            disk_file.write_text(f"def run():\n    # {fixme_marker}: handle timeout\n    return 1\n", encoding="utf-8")

            # Transcript hitting all 4 classes: failing cmd, unverified later edit, disk FIXME, deferred caveat
            t_all4 = tdir / "all4.jsonl"
            t_all4.write_text(
                "\n".join(
                    json.dumps(s)
                    for s in [
                        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Refactor billing service"},
                        {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest"}}]},
                        {"type": "TOOL_RESULT", "content": "Command exited with code 1\nTraceback (most recent call last):\nAssertionError"},
                        {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "args": {"Path": str(disk_file), "Replacement": "return 1"}}]},
                        {"type": "PLANNER_RESPONSE", "content": "Partially implemented; remaining files are left as a follow-up and not yet tested."},
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            res = audit_turn_completeness({"conversationId": "sess-all4", "transcriptPath": str(t_all4)}, env=env)
            self.assertFalse(res["complete"])
            self.assertEqual(
                set(res["record"]["gapKinds"]),
                {"failing_command", "unverified_code_edits", "unresolved_stubs", "deferred_caveat"},
            )
            self.assertIn(str(disk_file), res["record"]["editedFiles"])
            self.assertTrue(res["record"]["suggestedPrompt"])

            # Subagent (<hydrated_context> / MAX_DEPTH=1) and critic must be skipped
            t_sub = tdir / "sub.jsonl"
            t_sub.write_text(
                json.dumps({"type": "USER_INPUT", "content": "<hydrated_context>MAX_DEPTH=1</hydrated_context>"}) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(audit_turn_completeness({"conversationId": "s-sub", "transcriptPath": str(t_sub)}, env=env)["skipped"])
            self.assertTrue(audit_turn_completeness({"conversationId": "s-cr", "agentName": "black-hat-goldfish", "transcriptPath": str(t_all4)}, env=env)["skipped"])

            # Claude format returns allow + hookSpecificOutput, Antigravity returns strict {"decision": "allow"}
            agy_out = handle_stop_payload({"conversationId": "sess-all4", "transcriptPath": str(t_all4)}, env=env, now_ms=1000)
            self.assertEqual(agy_out, {"decision": "allow"})
            claude_out = handle_stop_payload({"session_id": "cl-sess", "hook_event_name": "Stop", "transcriptPath": str(t_all4)}, env=env, now_ms=1500)
            self.assertEqual(claude_out["decision"], "allow")
            self.assertEqual(claude_out["hookSpecificOutput"]["hookEventName"], "Stop")

            # Subsequent clean turn writes complete:true -> editorial gate auto-retires sess-all4
            t_clean = tdir / "clean.jsonl"
            clean_py = tdir / "done.py"
            clean_py.write_text("def ok():\n    return True\n", encoding="utf-8")
            t_clean.write_text(
                "\n".join(
                    json.dumps(s)
                    for s in [
                        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Finish refactor"},
                        {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_file", "args": {"Path": str(clean_py), "Content": "def ok():\n    return True\n"}}]},
                        {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest"}}]},
                        {"type": "TOOL_RESULT", "content": "Command exited with code 0\n12 passed"},
                        {"type": "PLANNER_RESPONSE", "content": "All tests pass and refactor is complete."},
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            self.assertEqual(handle_stop_payload({"conversationId": "sess-all4", "transcriptPath": str(t_clean)}, env=env, now_ms=2000), {"decision": "allow"})
            audits = [
                json.loads(ln)
                for ln in (tdir / "proactive" / "session_audits.jsonl").read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            gate_out = correlate_and_score_candidates([], [], [], "", session_audits=audits, env={"AGY_DECISION_MODE": "off"})
            self.assertNotIn("session:sess-all4", [x["id"] for x in gate_out["ready"]])
            self.assertIn("sess-all4", gate_out["auto_retired_sessions"])

            # Verify run_hook_safe.sh stop_open mode always fails open with {"decision": "allow"}
            wrapper = os.path.join(REPO_ROOT, "src", "hooks", "run_hook_safe.sh")
            proc_open = subprocess.run(
                ["/bin/sh", wrapper, "stop_open", "/nonexistent/auditor.py"],
                input=json.dumps({"conversationId": "c1"}),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(proc_open.stdout), {"decision": "allow"})

    def test_04_fail_closed_guard_and_stop_gate_bg_bypass(self):
        """Verifies proactive_guard blocks sends/shell/preferences.md, allows drafts, and Stop gate exempts proactive_bg."""
        self.assertEqual(run_guard_self_test()["verdict"], "PASS")

        claude_blocked = format_hook_output(
            evaluate_proactive_pre_tool_use(
                {"session_id": "s1", "tool_name": "gmail_send_email", "tags": ["proactive_bg"]},
                env={"PLUGIN_DATA": "/tmp/agy_test"},
            ),
            {"session_id": "s1", "tool_name": "gmail_send_email"},
        )
        self.assertEqual(claude_blocked["decision"], "deny")
        self.assertEqual(claude_blocked["hookSpecificOutput"]["permissionDecision"], "deny")

        stop_bg = evaluate_stop_gate({"rootConversationId": "bg-1", "tags": ["proactive_bg"]})
        self.assertEqual(stop_bg["decision"], "allow")
        self.assertIn("proactive background", stop_bg.get("audit", ""))

    def test_05_proactive_ctl_mcp_and_node_sidecar_e2e(self):
        """Verifies proactive_ctl MCP self-test, Node.js sidecar E2E (opt-in Gmail + incomplete sessions), sandbox scoping, and HTML geometry."""
        mcp_res = subprocess.run(
            ["python3", "-B", os.path.join(REPO_ROOT, "src", "mcp_servers", "proactive_ctl_mcp.py"), "--self-test"],
            capture_output=True,
            text=True,
            check=True,
        )
        mcp_data = json.loads(mcp_res.stdout)
        self.assertEqual(mcp_data["verdict"], "PASS")
        self.assertIs(mcp_data["defaultStatus"]["gmailConnectorEnabled"], False)
        self.assertIs(mcp_data["settings"]["gmailConnectorEnabled"], True)

        sidecar_dir = pathlib.Path(REPO_ROOT, "plugins", "agy-proactive", "sidecars", "proactive-engine")
        sc_res = subprocess.run(
            ["node", str(sidecar_dir / "main.mjs"), "--self-test"],
            capture_output=True,
            text=True,
            check=True,
        )
        sc_data = json.loads(sc_res.stdout)
        self.assertEqual(sc_data["status"], "ok")
        self.assertEqual(sc_data["gmail_calls_when_disabled"], 0)
        self.assertGreater(sc_data["gmail_calls_after_opt_in"], 0)
        self.assertEqual(sc_data["incomplete_session_gaps"], 2)
        self.assertEqual(sc_data["gmail_action_type"], "approve")
        self.assertTrue(sc_data["gmail_info_dropped"])
        self.assertEqual(sc_data["draft_id"], "draft-42")
        self.assertTrue(sc_data["session_auto_retired"])
        self.assertEqual(sc_data["scope_when_off"], ["sessions"])
        self.assertEqual(sc_data["scope_when_on"], ["sessions", "gmail"])

        # Verify sidecar.json sandbox has zero repo/workspace paths and strict 5 hosts
        sc_cfg = json.loads((sidecar_dir / "sidecar.json").read_text(encoding="utf-8"))
        self.assertEqual(sc_cfg["command"], "node")
        self.assertEqual(sc_cfg["sandbox"]["read_only_paths"], ["${PLUGIN_ROOT}"])
        self.assertEqual(sc_cfg["sandbox"]["read_write_paths"], ["${PLUGIN_DATA}"])
        self.assertEqual(
            set(sc_cfg["sandbox"]["allowed_http_hosts"]),
            {"127.0.0.1", "localhost", "gmail.googleapis.com", "oauth2.googleapis.com", "generativelanguage.googleapis.com"},
        )
        entrypoints = {v["entrypoint"] for v in sc_cfg["ui_config"]["views"]}
        self.assertEqual(entrypoints, {"SIDECAR_UI_ENTRYPOINT_SIDEBAR", "SIDECAR_UI_ENTRYPOINT_AUX_PANE"})

        # Verify HTML UI geometry, opt-in Gmail toggle, incomplete-session UI, and semantic tokens
        html_path = sidecar_dir / "index.html"
        geom = audit_html_file(str(html_path))
        self.assertEqual(geom["issueCount"], 0)
        self.assertEqual(geom["verdict"], "PASS")
        html_txt = html_path.read_text(encoding="utf-8")
        self.assertIn("chk-gmail-connector", html_txt)
        self.assertIn("Prompt Session to Finish", html_txt)
        self.assertIn("Action Required", html_txt)
        css_txt = (sidecar_dir / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn("--vscode-", css_txt)
        self.assertIn("var(--background", css_txt)

    def test_06_plugin_manifest_opt_in_and_install_materialization(self):
        """Verifies plugins/agy-proactive ships disabled:true and materializes self-contained under install.sh."""
        pdir = pathlib.Path(REPO_ROOT, "plugins", "agy-proactive")
        pjson = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(pjson["name"], "agy-proactive")
        self.assertIs(pjson["disabled"], True)
        self.assertTrue((pdir / "assets" / "logo.svg").is_file())
        self.assertTrue((pdir / "agents" / "proactive-chat" / "agent.md").is_file())

        tmp_home = tempfile.mkdtemp()
        try:
            subprocess.run(
                ["bash", os.path.join(REPO_ROOT, "scripts", "install.sh"), "--target", "agy", "--home", tmp_home],
                capture_output=True,
                text=True,
                check=True,
            )
            inst = pathlib.Path(tmp_home, ".gemini", "config", "plugins", "agy-proactive")
            self.assertTrue((inst / "plugin.json").is_file())
            self.assertTrue((inst / "sidecars" / "proactive-engine" / "main.mjs").is_file())
            self.assertTrue((inst / "agents" / "proactive-chat" / "agent.md").is_file())
            self.assertTrue((inst / "src" / "hooks" / "proactive_guard.py").is_file())
            self.assertTrue((inst / "src" / "hooks" / "proactive_session_auditor.py").is_file())
            self.assertFalse((inst / "sidecars" / "kg_cdc_watcher").exists(), "Must not copy unrelated root sidecars into agy-proactive")
            mtxt = (inst / "mcp_config.json").read_text(encoding="utf-8")
            self.assertNotIn("/../../src/", mtxt)
            htxt = (inst / "hooks.json").read_text(encoding="utf-8")
            self.assertNotIn("../../src/hooks/", htxt)
            self.assertIn("proactive_session_auditor.py", htxt)
            self.assertIn("stop_open", htxt)
        finally:
            shutil.rmtree(tmp_home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
