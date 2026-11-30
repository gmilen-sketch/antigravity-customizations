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
import shutil
import subprocess
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
