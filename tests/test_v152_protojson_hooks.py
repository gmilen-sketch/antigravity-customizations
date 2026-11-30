#!/usr/bin/env python3
"""
Role: Clean-Room Regression Suite for Antigravity Core 2.36.0 Strict `protojson` Hook Projection (v1.5.2).
Purpose: Verifies that `multi_harness_hook_adapter.py`, `lazy_plugin_bootstrap.py`, and
  `kg_pre_invocation_hook.py` emit strictly valid `hooks.proto` `protojson` result fields across
  all Antigravity Core 2.36+ lifecycle events (`PreToolUse`, `PostToolUse`, `PreInvocation`,
  `PostInvocation`, `Stop`) with zero unknown fields, while preserving full `hookSpecificOutput`
  and metadata fields whenever Claude Code harness mode is active.
How It Is Used: Executed via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v`.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

sys.dont_write_bytecode = True

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
for _p in (REPO_ROOT, SRC_DIR, os.path.join(SRC_DIR, "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from hooks.multi_harness_hook_adapter import (
    ANTIGRAVITY_ALLOWED_RESULT_KEYS,
    adapt_post_invocation,
    adapt_pre_invocation,
    adapt_pre_tool_use,
    adapt_stop,
    detect_target_harness,
    project_antigravity_hook_result,
)
from hooks.kg_pre_invocation_hook import sanitize_pre_invocation_hook_result


UNKNOWN_PROTOJSON_FIELDS = {
    "rootConversationId",
    "hookSpecificOutput",
    "matched_skills",
    "pinned_entities_count",
    "audit",
    "status",
    "version",
    "elapsed_ms",
}


class TestV152ProtojsonHooks(unittest.TestCase):
    def _clean_agy_env(self) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and k not in ("AGY_HOOK_HARNESS", "MULTI_HARNESS_TARGET")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    def test_37_antigravity_core_236_strict_protojson_all_events(self):
        """Verifies PreToolUse, PostToolUse, PreInvocation, PostInvocation, and Stop emit strictly valid hooks.proto fields under Antigravity Core 2.36+."""
        clean_env = self._clean_agy_env()
        adapter = os.path.join(REPO_ROOT, "src", "hooks", "multi_harness_hook_adapter.py")

        # 1. PreToolUse (Core 2.36 toolCall envelope: allow + force_ask + Role overwrite)
        allow_pre_tool = adapt_pre_tool_use(
            {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-236-1",
                "toolCall": {"id": "tc-1", "name": "run_command", "args": {"CommandLine": "echo hello"}},
            },
            harness="antigravity",
        )
        self.assertEqual(allow_pre_tool, {"decision": "allow"})

        deny_pre_tool = adapt_pre_tool_use(
            {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-236-1",
                "toolCall": {"id": "tc-2", "name": "run_command", "args": {"CommandLine": "rm -rf /var/important"}},
            },
            harness="antigravity",
        )
        self.assertEqual(deny_pre_tool["decision"], "force_ask")
        self.assertTrue(set(deny_pre_tool.keys()).issubset(ANTIGRAVITY_ALLOWED_RESULT_KEYS["PreToolUse"]))
        self.assertEqual(set(deny_pre_tool.keys()) & UNKNOWN_PROTOJSON_FIELDS, set())

        # 2. PreInvocation (idle -> {} and skill match via lastUserInput -> {"injectSteps": [...]})
        pre_idle = adapt_pre_invocation(
            {"hookEventName": "PreInvocation", "conversationId": "conv-236-2", "lastUserInput": "hello"},
            harness="antigravity",
        )
        self.assertEqual(pre_idle, {})

        pre_match = adapt_pre_invocation(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-236-2",
                "lastUserInput": "Design a multi-region GKE and Cloud Spanner architecture using universal-solution-architect",
            },
            harness="antigravity",
        )
        self.assertEqual(set(pre_match.keys()), {"injectSteps"})
        self.assertEqual(set(pre_match.keys()) & (UNKNOWN_PROTOJSON_FIELDS | {"decision"}), set())
        self.assertIn("systemMessage", pre_match["injectSteps"][0])

        # sanitize_pre_invocation_hook_result strips decision/reason/extra fields per PreInvocationHookResult
        sanitized_pre = sanitize_pre_invocation_hook_result({
            "injectSteps": pre_match["injectSteps"],
            "decision": "allow",
            "reason": "extra",
            "matched_skills": ["universal-solution-architect"],
        })
        self.assertEqual(set(sanitized_pre.keys()), {"injectSteps"})

        # 3. PostInvocation (idle -> {}, active verification -> {"injectSteps": [...]})
        post_idle = adapt_post_invocation(
            {"hookEventName": "PostInvocation", "conversationId": "conv-236-3"},
            harness="antigravity",
        )
        self.assertEqual(post_idle, {})
        self.assertNotIn("decision", post_idle)

        # 4. Stop (allow -> {"decision": "allow"}, zero audit/rootConversationId)
        stop_allow = adapt_stop(
            {"hookEventName": "Stop", "conversationId": "conv-236-4", "terminationReason": "USER_CANCEL"},
            harness="antigravity",
        )
        self.assertEqual(stop_allow, {"decision": "allow"})
        self.assertEqual(set(stop_allow.keys()) & UNKNOWN_PROTOJSON_FIELDS, set())

        # 5. End-to-end CLI invocation across all 5 event modes under Antigravity env
        cli_cases = [
            ("PreToolUse", {"hookEventName": "PreToolUse", "conversationId": "c-cli", "toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}}, ANTIGRAVITY_ALLOWED_RESULT_KEYS["PreToolUse"]),
            ("PostToolUse", {"hookEventName": "PostToolUse", "conversationId": "c-cli"}, set()),
            ("PreInvocation", {"hookEventName": "PreInvocation", "conversationId": "c-cli", "lastUserInput": "Use universal-solution-architect for GKE"}, ANTIGRAVITY_ALLOWED_RESULT_KEYS["PreInvocation"]),
            ("PostInvocation", {"hookEventName": "PostInvocation", "conversationId": "c-cli"}, ANTIGRAVITY_ALLOWED_RESULT_KEYS["PostInvocation"]),
            ("Stop", {"hookEventName": "Stop", "conversationId": "c-cli", "terminationReason": "USER_CANCEL"}, ANTIGRAVITY_ALLOWED_RESULT_KEYS["Stop"]),
        ]
        for ev_mode, payload, allowed in cli_cases:
            proc = subprocess.run(
                [sys.executable, "-B", adapter, "--event", ev_mode],
                cwd=REPO_ROOT,
                env=clean_env,
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                check=True,
            )
            parsed = json.loads(proc.stdout)
            self.assertTrue(
                set(parsed.keys()).issubset(allowed),
                f"CLI --event {ev_mode} emitted unknown protojson keys: {set(parsed.keys()) - allowed}",
            )
            self.assertEqual(set(parsed.keys()) & UNKNOWN_PROTOJSON_FIELDS, set())

        # Helper direct projection check
        self.assertEqual(
            project_antigravity_hook_result("PreInvocation", {"decision": "allow", "injectSteps": [], "terminationBehavior": ""}),
            {},
        )

    def test_38_claude_code_harness_retains_hook_specific_output(self):
        """Verifies Claude Code harness mode (via CLAUDE_* env, UserPromptSubmit event, or snake_case payload) retains hookSpecificOutput."""
        adapter = os.path.join(REPO_ROOT, "src", "hooks", "multi_harness_hook_adapter.py")
        claude_env = {**self._clean_agy_env(), "CLAUDE_PROJECT_DIR": "/tmp/claude-workspace"}

        self.assertEqual(detect_target_harness({}, mode="PreToolUse", env=claude_env), "claude")
        self.assertEqual(detect_target_harness({}, mode="UserPromptSubmit", env=self._clean_agy_env()), "claude")
        self.assertEqual(detect_target_harness({"conversationId": "agy-1"}, mode="PreToolUse", env=self._clean_agy_env()), "antigravity")

        # PreToolUse under CLAUDE_PROJECT_DIR preserves hookSpecificOutput
        proc_tool = subprocess.run(
            [sys.executable, "-B", adapter, "PreToolUse"],
            cwd=REPO_ROOT,
            env=claude_env,
            input=json.dumps({"session_id": "cl-1", "tool_name": "Bash", "tool_input": {"command": "rm -rf /"}}),
            text=True,
            capture_output=True,
            check=True,
        )
        tool_out = json.loads(proc_tool.stdout)
        self.assertEqual(tool_out["decision"], "force_ask")
        self.assertEqual(tool_out["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertEqual(tool_out["hookSpecificOutput"]["permissionDecision"], "ask")
        self.assertEqual(tool_out["rootConversationId"], "cl-1")

        # UserPromptSubmit preserves hookSpecificOutput.additionalContext and matched_skills
        proc_prompt = subprocess.run(
            [sys.executable, "-B", adapter, "UserPromptSubmit"],
            cwd=REPO_ROOT,
            env=self._clean_agy_env(),
            input=json.dumps({"session_id": "cl-2", "prompt": "Design GKE topology with universal-solution-architect"}),
            text=True,
            capture_output=True,
            check=True,
        )
        prompt_out = json.loads(proc_prompt.stdout)
        self.assertEqual(prompt_out["decision"], "allow")
        self.assertEqual(prompt_out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("universal-solution-architect", prompt_out["hookSpecificOutput"]["additionalContext"])
        self.assertGreaterEqual(len(prompt_out["matched_skills"]), 1)

        # Stop under Claude env preserves audit and rootConversationId
        proc_stop = subprocess.run(
            [sys.executable, "-B", adapter, "Stop"],
            cwd=REPO_ROOT,
            env=claude_env,
            input=json.dumps({"session_id": "cl-3", "stop_hook_active": True}),
            text=True,
            capture_output=True,
            check=True,
        )
        stop_out = json.loads(proc_stop.stdout)
        self.assertEqual(stop_out["decision"], "allow")
        self.assertIn("audit", stop_out)

    def test_39_lazy_plugin_bootstrap_strict_hook_stdout_vs_cli(self):
        """Verifies lazy_plugin_bootstrap.py emits {} by default (PreInvocation hook mode) and full JSON under --full-host-reconcile."""
        bootstrap = os.path.join(REPO_ROOT, "src", "hooks", "lazy_plugin_bootstrap.py")
        wrapper = os.path.join(REPO_ROOT, "src", "hooks", "run_hook_safe.sh")
        tmp_home = tempfile.mkdtemp(prefix="agw_boot_236_")
        try:
            env = {**self._clean_agy_env(), "HOME": tmp_home}

            # 1. Cold default hook invocation -> reconciles host and emits strictly {}
            cold_hook = subprocess.run(
                [sys.executable, "-B", bootstrap, "--home", tmp_home],
                cwd=REPO_ROOT,
                env=env,
                input=json.dumps({"hookEventName": "PreInvocation", "conversationId": "c-boot-1"}),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(cold_hook.stdout), {})
            self.assertTrue(pathlib.Path(tmp_home, ".gemini", "antigravity", "knowledge_graph.json").is_file())
            self.assertTrue(pathlib.Path(tmp_home, ".gemini", "config", "projects", "automations.json").is_file())

            # 2. Warm hook invocation through run_hook_safe.sh -> strictly {}
            warm_hook = subprocess.run(
                ["/bin/sh", wrapper, "./src/hooks/lazy_plugin_bootstrap.py"],
                cwd=REPO_ROOT,
                env=env,
                input=json.dumps({"hookEventName": "PreInvocation", "conversationId": "c-boot-2"}),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(warm_hook.stdout), {})

            # 3. Explicit --full-host-reconcile CLI flag emits full status JSON
            full_cli = subprocess.run(
                [sys.executable, "-B", bootstrap, "--full-host-reconcile", "--home", tmp_home],
                cwd=REPO_ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            cli_out = json.loads(full_cli.stdout)
            self.assertEqual(cli_out["status"], "bootstrapped")
            self.assertEqual(cli_out["decision"], "allow")
            self.assertEqual(cli_out["version"], pathlib.Path(REPO_ROOT, "VERSION").read_text(encoding="utf-8").strip())
            self.assertTrue(cli_out["kg_seeded"])
            self.assertIn("elapsed_ms", cli_out)
        finally:
            shutil.rmtree(tmp_home, ignore_errors=True)

    def test_40_mcp_tool_names_strict_64char_limit_root_and_packs(self):
        """Verifies every MCP tool across root and all 4 modular packs satisfies ^[a-zA-Z0-9_-]{1,64}$ under mcp_<plugin>_<server>_<tool>."""
        tool_re = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
        rpc_input = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "audit", "version": "1.5.3"}}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
        )
        root_path = pathlib.Path(REPO_ROOT)
        plugin_configs = [(json.loads((root_path / "plugin.json").read_text(encoding="utf-8"))["name"], root_path, root_path / "mcp_config.json")]
        for pdir in sorted((root_path / "plugins").iterdir()):
            if pdir.is_dir() and (pdir / "mcp_config.json").is_file():
                pname = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))["name"]
                plugin_configs.append((pname, pdir, pdir / "mcp_config.json"))

        self.assertEqual(len(plugin_configs), 5, "Expected root plugin + 4 modular packs")
        checked_root_tools = 0
        checked_pack_tools = 0
        max_full_len = 0
        env = {**self._clean_agy_env(), "PYTHONDONTWRITEBYTECODE": "1"}

        for plugin_name, plugin_root, mcfg_path in plugin_configs:
            servers = json.loads(mcfg_path.read_text(encoding="utf-8"))["mcpServers"]
            for srv_name, scfg in servers.items():
                cmd = [scfg["command"]] + [
                    a.replace("${PLUGIN_ROOT}", str(plugin_root)).replace("${PLUGIN_DATA}", "/tmp/agy_test_data")
                    for a in scfg.get("args", [])
                ]
                proc = subprocess.run(
                    cmd,
                    cwd=str(plugin_root),
                    env=env,
                    input=rpc_input,
                    text=True,
                    capture_output=True,
                    timeout=15,
                    check=True,
                )
                tools = []
                for ln in proc.stdout.splitlines():
                    ln = ln.strip()
                    if not ln.startswith("{"):
                        continue
                    obj = json.loads(ln)
                    if obj.get("id") == 2 and "result" in obj:
                        tools = [t["name"] for t in obj["result"].get("tools", [])]
                self.assertGreaterEqual(len(tools), 1, f"{plugin_name}/{srv_name} returned 0 tools")
                for tname in tools:
                    full_name = f"mcp_{plugin_name}_{srv_name}_{tname}"
                    max_full_len = max(max_full_len, len(full_name))
                    self.assertLessEqual(
                        len(full_name),
                        64,
                        f"MCP tool exceeds 64-char limit ({len(full_name)}): {full_name}",
                    )
                    self.assertRegex(
                        full_name,
                        tool_re,
                        f"MCP tool violates ^[a-zA-Z0-9_-]{{1,64}}$: {full_name}",
                    )
                    if plugin_root == root_path:
                        checked_root_tools += 1
                    else:
                        checked_pack_tools += 1

        self.assertEqual(checked_root_tools, 29)
        self.assertGreaterEqual(checked_pack_tools, 20)
        self.assertLessEqual(max_full_len, 64)

        # Verify backward-compatible Python aliases and Node index.js legacy tools/call routing
        import autonomy_engine.mcp_autonomy_hub as hub_mod
        import knowledge_graph.kg_mcp_server as kg_mod
        import diagram_renderer.diagram_mcp_server as diag_mod
        import six_hats_evaluator.six_hats_mcp_server as hats_mod
        import mcp_servers.browser_cdp_mcp as cdp_mod
        import mcp_servers.cloud_telemetry_mcp as tel_mod
        import mcp_servers.workspace_docs_mcp as docs_mod

        self.assertIs(hub_mod.query_knowledge_graph, hub_mod.query_kg)
        self.assertIs(hub_mod.hydrate_subagent_envelope, hub_mod.hydrate_envelope)
        self.assertIs(hub_mod.verify_quality_circuit_breakers, hub_mod.verify_breakers)
        self.assertIs(kg_mod.kg_search_entities, kg_mod.search_entities)
        self.assertIs(kg_mod.kg_get_subgraph_context, kg_mod.get_subgraph)
        self.assertIs(diag_mod.render_gcp_architecture, diag_mod.render_gcp_arch)
        self.assertIs(diag_mod.process_markdown_diagrams, diag_mod.render_md_diags)
        self.assertIs(hats_mod.evaluate_architecture_six_hats, hats_mod.eval_six_hats)
        self.assertIs(cdp_mod.cdp_shadow_dom_snapshot, cdp_mod.shadow_dom_snapshot)
        self.assertIs(tel_mod.discover_billing_export_tables, tel_mod.discover_billing)
        self.assertIs(tel_mod.query_cloud_monitoring, tel_mod.query_monitoring)
        self.assertIs(tel_mod.query_bigquery_billing, tel_mod.query_bq_billing)
        self.assertIs(docs_mod.build_agent_ssot_v1_tab3, docs_mod.build_ssot_tab3)
        self.assertIs(docs_mod.build_cloudstyle_4card_slide, docs_mod.build_4card_slide)
        self.assertIs(docs_mod.build_3row_sheet_staging_diff, docs_mod.build_sheet_diff)

        # Verify Node google_workspace accepts both short and legacy tool names in tools/call (dispatches past "Tool not found")
        ws_req = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "gmail_list_msgs", "arguments": {}}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "gmail_list_messages", "arguments": {}}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "sheets_create_spreadsheet", "arguments": {"title": "t"}}}) + "\n"
        )
        ws_env = {**env, "HOME": "/tmp/nonexistent_agy_home_ws_test"}
        ws_proc = subprocess.run(
            ["node", str(root_path / "src" / "mcp_google_workspace" / "index.js")],
            cwd=str(root_path),
            env=ws_env,
            input=ws_req,
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        ws_replies = [json.loads(ln) for ln in ws_proc.stdout.splitlines() if ln.strip().startswith("{")]
        self.assertEqual(len(ws_replies), 3)
        for rep in ws_replies:
            txt = rep["result"]["content"][0]["text"]
            self.assertNotIn("Tool not found", txt, f"Alias routing failed: {txt}")

    def test_41_pre_tool_use_block_normalized_to_deny_and_last_user_input(self):
        """Verifies PreToolUse 'block' decisions normalize to strict hooks.proto 'deny' under Antigravity, while preserving Claude Code compatibility, and kg_pre_invocation_hook reads lastUserInput."""
        # Trigger zero_latex rule (returns decision='block') via adapt_pre_tool_use
        latex_payload_agy = {
            "hookEventName": "PreToolUse",
            "conversationId": "conv-latex-1",
            "toolCall": {
                "id": "tc-latex",
                "name": "mcp_google_workspace_create_doc",
                "args": {"content": r"Formula: $$\frac{a}{b}$$"},
            },
        }
        agy_res = adapt_pre_tool_use(latex_payload_agy, harness="antigravity")
        self.assertEqual(agy_res["decision"], "deny")
        self.assertTrue(set(agy_res.keys()).issubset(ANTIGRAVITY_ALLOWED_RESULT_KEYS["PreToolUse"]))
        self.assertIn("Zero-LaTeX", agy_res.get("reason", ""))

        # Claude Code harness still receives hookSpecificOutput.permissionDecision == 'deny'
        latex_payload_claude = {
            "session_id": "cl-latex-1",
            "tool_name": "mcp_google_workspace_create_doc",
            "tool_input": {"content": r"Formula: $$\frac{a}{b}$$"},
        }
        claude_res = adapt_pre_tool_use(latex_payload_claude, harness="claude")
        self.assertEqual(claude_res["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Zero-LaTeX", claude_res.get("reason", ""))

        # Direct kg_pre_invocation_hook.py CLI honors lastUserInput and emits strict PreInvocationHookResult
        kg_hook = os.path.join(REPO_ROOT, "src", "hooks", "kg_pre_invocation_hook.py")
        conv_id = f"conv-last-input-236-{uuid.uuid4().hex[:10]}"
        shm_base = "/dev/shm" if os.path.isdir("/dev/shm") else "/tmp"
        cache_files = (
            os.path.join(shm_base, f"kg_eph_once_{conv_id}.txt"),
            os.path.join("/dev/shm", f"agw_turn_cache_{conv_id}.json"),
            os.path.join("/dev/shm", f"kg_session_pinned_{conv_id}.json"),
        )
        try:
            proc = subprocess.run(
                [sys.executable, "-B", kg_hook],
                cwd=REPO_ROOT,
                env=self._clean_agy_env(),
                input=json.dumps({
                    "hookEventName": "PreInvocation",
                    "conversationId": conv_id,
                    "lastUserInput": "Design a multi-region GKE architecture using universal-solution-architect",
                }),
                text=True,
                capture_output=True,
                check=True,
            )
            kg_out = json.loads(proc.stdout)
            self.assertTrue(set(kg_out.keys()).issubset(ANTIGRAVITY_ALLOWED_RESULT_KEYS["PreInvocation"]))
            self.assertIn("injectSteps", kg_out)
            self.assertIn("universal-solution-architect", kg_out["injectSteps"][0]["systemMessage"]["systemMessage"])
        finally:
            for cpath in cache_files:
                if os.path.exists(cpath):
                    try:
                        os.unlink(cpath)
                    except OSError:
                        pass


if __name__ == "__main__":
    unittest.main()
