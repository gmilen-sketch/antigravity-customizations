#!/usr/bin/env python3
"""
Role: Clean-Room Regression Test Suite for v1.6.0 CE Autonomy Engine Parity Upgrades.
Purpose: Verifies all 13 clean-room P0/P1/P2 upgrades end-to-end:
  - P0-1: Active GA model catalog & Rule 28 retiring-model / residency lifecycle checks
  - P0-2: Core 2.38+ SessionStart, PostToolUse overwriteResult, fail-closed run_hook_safe.sh, Proactive bypass
  - P0-3: Sidecar sandbox blocks, portable runtime_paths.py, symlink-safe flock KG serving cache
  - P0-4: Black-Hat Stop Gate v4.19-v4.21 (NL-4 risk tiers, C11 --help, C12e mock-shadowing, C15c, Goldfish v4.21)
  - P1-1..P1-6: Post-edit Python sanity guard, Router v5.1, unbounded scan guard, IML-V2 memory governance,
    One-Screen Storybook + Adaptive Surfacing, #T5e compaction handoff + IMP-01/02/07 + Mid-Turn JIT relay,
    and local external draft sanitization
  - P2-1..P2-3: Conditional model_decision rules, install.sh --profile, cloud calculators, BENTO renderer,
    GDocs v2.66.1 UTF-16/516pt/external-sec7, OKF dual-SHA256/SHACL, Polyphonic diffusion, macOS CDP,
    UI geometry auditor host CSS vars, and benchmark failed-transcript retention.
How It Is Used: Executed via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v`.
"""

import datetime
import json
import os
import pathlib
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

from hooks.rules.deprecated_models import (
    ACTIVE_GA_MODEL_CATALOG,
    check as check_deprecated_models,
    validate_model_retirement_and_residency_lifecycle,
)
from hooks.rules.destructive_commands import check as check_destructive, check_unbounded_filesystem_scan
from hooks.rules.r31_hook_integrity_guard import (
    enforce_actor_class_memory_write_authority,
    evaluate_memory_write_bounds_and_blind_edit_guard,
)
from hooks.rules.rule_11_anonymization import check_local_external_draft_sanitization
from hooks.multi_harness_hook_adapter import (
    ANTIGRAVITY_ALLOWED_RESULT_KEYS,
    adapt_post_tool_use,
    adapt_pre_invocation,
    adapt_pre_tool_use,
    adapt_stop,
)
from hooks.execution_mode_router import classify_execution_mode, is_native_proactive_hook_payload
from hooks.post_edit_sanity_guard import audit_python_file, check_post_edit_payload
from hooks.context_handoff_and_jit import (
    assess_t5e_context_pressure,
    check_adversarial_wave_cap,
    check_compaction_handoff_gate,
    consume_posttool_jit_relay,
    goldfish_py_ast_allows_readonly,
    record_posttool_jit_signal,
)
from hooks.stop_gate_lib.v421_calibration import (
    audit_mock_shadowing_c12e,
    audit_visual_cognitive_load_c15c,
    check_storybook_structure_v421,
    classify_risk_tier_v421,
    is_readonly_help_command,
    validate_structural_goldfish_dossier,
)
from hooks.agent_stop_black_hat_gate import is_mutating_command
from utils.runtime_paths import resolve_cache_dir, resolve_kg_cdc_events_path
from knowledge_graph.kg_serving_cache import hydrate_serving_cache
from knowledge_graph.okf_knowledge_compiler import export_sharded_ambient_kg_index
from knowledge_graph.validate_okf import validate_captures_dual_sha256_and_shacl
from autonomy_engine.adaptive_surfacing_engine import run_self_test as surfacing_self_test
from autonomy_engine.cloud_calculators import run_self_test as calculators_self_test
from autonomy_engine.polyphonic_retriever import PolyphonicRetriever
from diagram_renderer.render_bento_topology import run_self_test as bento_self_test
from mcp_google_workspace.agent_ssot_formatter import run_self_test as gdocs_self_test
from playwright_scraper.audit_web_ui_geometry import audit_html_and_svg_content
from playwright_scraper.cdp_navigator import build_darwin_osascript_main_world_js


class TestV160CeSyncUpgrades(unittest.TestCase):
    def test_42_p0_1_active_ga_model_catalog_and_residency(self):
        """P0-1: Verifies Gemini 4 Neon/Carbon/Hydrogen, Nano Banana 3, retiring 3.6 Flash block, and residency checks."""
        self.assertIn("gemini-4-neon", ACTIVE_GA_MODEL_CATALOG["flagship"])
        self.assertIn("gemini-4-hydrogen", ACTIVE_GA_MODEL_CATALOG["balanced"])
        self.assertIn("gemini-nano-banana-3", ACTIVE_GA_MODEL_CATALOG["media"])
        retiring = "gemini-3" + ".6-flash"
        blocked = check_deprecated_models("write_file", {"Content": f"model = '{retiring}'"})
        self.assertIsNotNone(blocked)
        self.assertEqual(blocked["decision"], "deny")
        self.assertIn("gemini-4-hydrogen", blocked["reason"])

        res_global_err = validate_model_retirement_and_residency_lifecycle(
            "gemini-4-neon",
            retirement_date_iso="2027-01-15",
            region="global",
            require_regional_residency=True,
            now_utc=datetime.date(2026, 12, 12),
        )
        self.assertFalse(res_global_err["valid"])
        self.assertTrue(any("retires in" in w for w in res_global_err["warnings"]))

    def test_43_p0_2_core_238_hooks_proactive_bypass_and_fail_closed(self):
        """P0-2: Verifies PostToolUse overwriteResult, Proactive Swarm bypass, and fail-closed run_hook_safe.sh."""
        self.assertIn("overwriteResult", ANTIGRAVITY_ALLOWED_RESULT_KEYS["PostToolUse"])
        pro_payload = {"hideFromConversationList": True, "hookEventName": "PreToolUse", "toolName": "run_command", "toolArgs": {"CommandLine": "rm -rf /var/data"}}
        self.assertTrue(is_native_proactive_hook_payload(pro_payload))
        self.assertEqual(adapt_pre_tool_use(pro_payload, harness="antigravity"), {"decision": "allow"})
        self.assertEqual(adapt_pre_invocation({"hideFromConversationList": True, "lastUserInput": "design gke"}, harness="antigravity"), {})
        self.assertEqual(adapt_stop({"hideFromConversationList": True}, harness="antigravity"), {"decision": "allow"})

        # run_hook_safe.sh fail-closed on missing script for mutating PreToolUse vs allow for read_file
        wrapper = os.path.join(REPO_ROOT, "src", "hooks", "run_hook_safe.sh")
        r_mut = subprocess.run(
            ["/bin/sh", wrapper, "allow", "/nonexistent/missing_hook.py"],
            input=json.dumps({"toolCall": {"name": "write_file", "args": {"Path": "/tmp/x"}}}),
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(r_mut.stdout)["decision"], "force_ask")
        r_ro = subprocess.run(
            ["/bin/sh", wrapper, "allow", "/nonexistent/missing_hook.py"],
            input=json.dumps({"toolCall": {"name": "read_file", "args": {"Path": "/tmp/x"}}}),
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(r_ro.stdout)["decision"], "allow")

    def test_44_p0_3_sidecar_sandboxes_portable_paths_and_symlink_flock_cache(self):
        """P0-3: Verifies all 3 sidecars declare sandboxes and symlink-safe flock KG warm cache preserves symlinks."""
        for sname in ("autonomy-dashboard", "kg_cdc_watcher", "daily-nightly-dreaming-engine"):
            sc = json.loads(pathlib.Path(REPO_ROOT, "sidecars", sname, "sidecar.json").read_text(encoding="utf-8"))
            self.assertIn("sandbox", sc, f"Missing sandbox block in sidecars/{sname}/sidecar.json")
            self.assertIn("read_write_paths", sc["sandbox"])

        with tempfile.TemporaryDirectory() as tmp:
            fake_env = {"HOME": tmp, "PLUGIN_DATA": os.path.join(tmp, "pdata"), "AGY_FORCE_DISK_CACHE": "1"}
            self.assertNotEqual(str(resolve_cache_dir(env=fake_env)), "/dev/shm")
            self.assertTrue(str(resolve_kg_cdc_events_path(env=fake_env)).startswith(os.path.join(tmp, "pdata")))

            kg_src = os.path.join(tmp, "kg.json")
            real_cache = os.path.join(tmp, "real_cache.json")
            link_cache = os.path.join(tmp, "link_cache.json")
            with open(kg_src, "w", encoding="utf-8") as fh:
                json.dump({"version": "2.0-OKF-v0.2", "nodes": [{"id": "n1", "label": "Node 1"}], "edges": []}, fh)
            os.symlink(real_cache, link_cache)
            res = hydrate_serving_cache(kg_src, cache_path=link_cache)
            self.assertEqual(res["status"], "ok")
            self.assertTrue(os.path.islink(link_cache), "Atomic write must preserve cache symlink")
            self.assertTrue(os.path.isfile(real_cache))

    def test_45_p0_4_stop_gate_v421_calibration_and_goldfish_contract(self):
        """P0-4: Verifies C11 --help exemption, risk-tiered NL-4, C12e mock shadowing, C15c, and Goldfish v4.21."""
        self.assertTrue(is_readonly_help_command("gchat mutate edit-message --help"))
        self.assertFalse(is_mutating_command("gchat mutate edit-message --help"))

        t1 = classify_risk_tier_v421(["src/foo.py"], has_passing_local_tests=True)
        self.assertEqual(t1["tier"], "T1-Routine")
        self.assertTrue(t1["nl4_fast_path_eligible"])

        t4 = classify_risk_tier_v421(["src/hooks/sentinel_dispatch.py"], has_passing_local_tests=True)
        self.assertEqual(t4["tier"], "T4-Adversarial")
        self.assertFalse(t4["nl4_fast_path_eligible"])

        with tempfile.TemporaryDirectory() as tmp:
            prod = os.path.join(tmp, "calc.py")
            tst = os.path.join(tmp, "test_calc.py")
            pathlib.Path(prod).write_text("def compute(x):\n    return x + 1\n", encoding="utf-8")
            pathlib.Path(tst).write_text("from unittest.mock import patch\nwith patch('calc.compute'):\n    pass\n", encoding="utf-8")
            c12e = audit_mock_shadowing_c12e([prod], [tst])
            self.assertFalse(c12e["passed"])

        c15c = audit_visual_cognitive_load_c15c(
            [{"tool_calls": [{"name": "render_bar_chart"}, {"name": "render_stat_cards"}]}],
            '<agent-embed src="file:///a.html" height="400"></agent-embed>',
        )
        self.assertFalse(c15c["passed"])
        self.assertGreaterEqual(len(c15c["issues"]), 2)
        self.assertTrue(check_storybook_structure_v421("Short concise direct reply.")["passed"])
        self.assertTrue(validate_structural_goldfish_dossier("## FORENSIC_EVIDENCE_DOSSIER\nDISCREPANCY_COUNT: 0")["valid"])
        gf_md = pathlib.Path(REPO_ROOT, "agents", "black-hat-goldfish", "agent.md").read_text(encoding="utf-8")
        self.assertIn("manage_task", gf_md)
        self.assertIn("EXEC_PROVEN_BUG", gf_md)

    def test_46_p1_sanity_guard_router_scan_memory_surfacing_compaction_drafts(self):
        """P1-1..P1-6: Verifies PostToolUse Python guard, Router v5.1, scan guard, IML-V2, surfacing, #T5e, and drafts."""
        with tempfile.TemporaryDirectory() as tmp:
            bad_py = os.path.join(tmp, "bad.py")
            pathlib.Path(bad_py).write_text("def f(x: List[int] = []):\n    return x\n", encoding="utf-8")
            warns = audit_python_file(bad_py, prior_src="")
            codes = {w["code"] for w in warns}
            self.assertIn("MISSING_TYPING_IMPORT", codes)
            self.assertIn("MUTABLE_DEFAULT_ARG", codes)
            pt_out = adapt_post_tool_use(
                {"hookEventName": "PostToolUse", "toolCall": {"name": "write_file", "args": {"Path": bad_py}}, "result": "ok"},
                harness="antigravity",
            )
            self.assertIn("overwriteResult", pt_out)

            # IML-V2-03 HIDDEN sharding
            shard_res = export_sharded_ambient_kg_index(
                [{"id": f"e{i}", "label": f"Entity {i}", "description": "x" * 180} for i in range(40)],
                os.path.join(tmp, "shards"),
                max_shard_bytes=2048,
            )
            self.assertGreaterEqual(shard_res["shard_count"], 2)
            self.assertIn("visibility: HIDDEN", pathlib.Path(shard_res["shards"][0]).read_text(encoding="utf-8"))

        # Router v5.1 + Unbounded scan guard
        r_shm = classify_execution_mode("Fix /dev/shm/swe_box/app.py", cwd="/dev/shm/swe_box")
        self.assertTrue(r_shm["is_isolated_swe"])
        r_home = classify_execution_mode("Write /tmp/c9_out.md", cwd="/home/u/proj", env={"HOME": "/home/u"})
        self.assertEqual(r_home["mode"], "enterprise_domain")
        self.assertIsNotNone(check_unbounded_filesystem_scan("find / -name '*.py'"))
        self.assertEqual(check_destructive("run_command", {"CommandLine": "grep -rn secret ~"})["decision"], "deny")

        # IML-V2-01/02 memory governance
        self.assertEqual(
            enforce_actor_class_memory_write_authority("write_file", "/home/u/memory/default/a.md", actor_class="black-hat-goldfish")["decision"],
            "deny",
        )
        self.assertEqual(
            evaluate_memory_write_bounds_and_blind_edit_guard(
                "edit_file", {"Path": "/tmp/memory/default/a.md", "Replacement": "hi"}, truncated_memory_paths={"/tmp/memory/default/a.md"}
            )["decision"],
            "deny",
        )

        # Surfacing, #T5e, IMP-01/02/07, Mid-Turn JIT, External drafts
        self.assertEqual(surfacing_self_test()["verdict"], "PASS")
        self.assertEqual(assess_t5e_context_pressure(model_name="gemini-4-neon", effective_tokens_override=470_000)["level"], "handoff_required")
        self.assertIsNotNone(check_compaction_handoff_gate("edit_file", {}, [{"content": "<CONTEXT_SUMMARY>"} for _ in range(3)]))
        self.assertIsNotNone(check_adversarial_wave_cap("invoke_subagent", {"TypeName": "black-hat-goldfish"}, [{"tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "black-hat-goldfish"}}]} for _ in range(3)]))
        self.assertTrue(goldfish_py_ast_allows_readonly("python3 -B -c 's = \"write_text\"; print(s)'"))
        record_posttool_jit_signal("cid-v160", "run_command", "error: unrecognized arguments: --foo")
        self.assertIn("ERR_CLI_UNRECOGNIZED_FLAG", consume_posttool_jit_relay("cid-v160"))
        draft_deny = check_local_external_draft_sanitization("/tmp/customer_proposal.md", "Dear Customer, see /home/alice/notes and project_number: 123456789012")
        self.assertIsNotNone(draft_deny)
        self.assertEqual(draft_deny["decision"], "deny")

    def test_47_p2_conditional_rules_calculators_bento_gdocs_okf_cdp_ui(self):
        """P2-1..P2-3: Verifies model_decision rules, calculators, BENTO, GDocs UTF-16, OKF SHACL, diffusion, CDP & UI auditor."""
        rules_cfg = json.loads(pathlib.Path(REPO_ROOT, "rules.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rules_cfg["rules"]), 6)
        self.assertEqual(sum(1 for r in rules_cfg["rules"] if r.get("alwaysOn") is False), 3)
        for md_name in ("rule-architect-and-owl-dag.md", "rule-workspace-docs-slides.md", "rule-eval-and-benchmark.md"):
            txt = pathlib.Path(REPO_ROOT, "rules", md_name).read_text(encoding="utf-8")
            self.assertIn("trigger: model_decision", txt)

        self.assertEqual(calculators_self_test()["verdict"], "PASS")
        self.assertEqual(bento_self_test()["verdict"], "PASS")
        self.assertEqual(gdocs_self_test()["verdict"], "PASS")

        # OKF SHACL + Polyphonic diffusion + macOS CDP + Host CSS var audit
        shacl_bad = validate_captures_dual_sha256_and_shacl(os.path.join(REPO_ROOT, "kb"), {"nodes": [{"id": "a"}], "edges": [{"source": "a", "target": "missing"}]})
        self.assertFalse(shacl_bad["valid"])
        diff = PolyphonicRetriever().diffuse_1hop_with_confidence_gate({"a": 0.8}, [{"source": "a", "target": "b", "weight": 0.9}])
        self.assertIn("b", diff["diffused_nodes"])
        self.assertEqual(build_darwin_osascript_main_world_js("document.title")[0], "osascript")
        ui_res = audit_html_and_svg_content('<div class="bg-[var(--card)] text-[var(--foreground)] border-[var(--card-border)]">OK</div>')
        self.assertEqual(ui_res["verdict"], "PASS")

    def test_48_adversarial_edge_case_regression_matrix(self):
        """Regression suite locking all 11 adversarial findings across hooks, rules, AST guards, and calibration."""
        wrapper = os.path.join(REPO_ROOT, "src", "hooks", "run_hook_safe.sh")
        # 1. --event=Stop / --event=PostToolUse & malformed JSON fail-closed (both missing AND real adapter)
        adapter = os.path.join(REPO_ROOT, "src", "hooks", "multi_harness_hook_adapter.py")
        r_eq_stop = subprocess.run(["/bin/sh", wrapper, "/nonexistent/x.py", "--event=Stop"], input="{}", capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r_eq_stop.stdout)["decision"], "continue")
        r_eq_pt = subprocess.run(["/bin/sh", wrapper, "/nonexistent/x.py", "--event=PostToolUse"], input="{}", capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r_eq_pt.stdout), {})
        r_bad_json = subprocess.run(["/bin/sh", wrapper, "allow", "/nonexistent/x.py"], input="{not-json", capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r_bad_json.stdout)["decision"], "force_ask")
        r_bad_real = subprocess.run(["/bin/sh", wrapper, "allow", adapter, "--event", "PreToolUse"], input="{not-json", capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r_bad_real.stdout)["decision"], "force_ask")

        # 2. Free-text title containing 'proactive_swarm' must NOT bypass; TimeoutExpired/OSError fails closed
        fake_title = {"hookEventName": "PreToolUse", "title": "Fix proactive_swarm tests", "toolName": "run_command", "toolArgs": {"CommandLine": "rm -rf /var/data"}}
        self.assertFalse(is_native_proactive_hook_payload(fake_title))
        self.assertEqual(adapt_pre_tool_use(fake_title, harness="antigravity")["decision"], "force_ask")
        from unittest import mock as _mock
        with _mock.patch("hooks.multi_harness_hook_adapter.subprocess.run", side_effect=subprocess.TimeoutExpired("cmd", 15)):
            self.assertEqual(adapt_pre_tool_use({"toolName": "write_file", "toolArgs": {"Path": "a.py"}}, harness="antigravity")["decision"], "force_ask")
            self.assertEqual(adapt_pre_tool_use({"toolName": "read_file", "toolArgs": {"Path": "a.py"}}, harness="antigravity")["decision"], "allow")

        # 3-4. Claude PostToolUse Write/tool_input + @property/@overload no false-positive DUPLICATE_DEF_SHADOW
        with tempfile.TemporaryDirectory() as tmp:
            bad_py = os.path.join(tmp, "claude_bad.py")
            pathlib.Path(bad_py).write_text("def g(x: List[int]):\n    return x\n", encoding="utf-8")
            cl_pt = adapt_post_tool_use({"tool_name": "Write", "tool_input": {"file_path": bad_py}}, harness="claude")
            self.assertIn("MISSING_TYPING_IMPORT", cl_pt["hookSpecificOutput"]["additionalContext"])
            prop_py = os.path.join(tmp, "props.py")
            pathlib.Path(prop_py).write_text(
                "from functools import singledispatch\nfrom typing import overload\nclass C:\n    @property\n    def x(self): return 1\n    @x.setter\n    def x(self, v): self._x = v\n@overload\ndef h(a: int) -> int: ...\n@overload\ndef h(a: str) -> str: ...\n@singledispatch\ndef sd(v): return v\n@sd.register(int)\ndef _(v): return v + 1\n@sd.register(str)\ndef _(v): return v.upper()\n",
                encoding="utf-8",
            )
            self.assertEqual([w for w in audit_python_file(prop_py, prior_src="") if w["code"] == "DUPLICATE_DEF_SHADOW"], [])

            # 5. Deprecated model in multi_replace_file_content + allow migrating AWAY from banned slug + datetime now_utc
            retiring_15 = "gemini-1" + ".5-pro"
            mr = check_deprecated_models("multi_replace_file_content", {"ReplacementChunks": [{"ReplacementContent": retiring_15}]})
            self.assertIsNotNone(mr)
            mr_migrate = check_deprecated_models("multi_replace_file_content", {"ReplacementChunks": [{"TargetContent": retiring_15, "ReplacementContent": "gemini-4-argon"}]})
            self.assertIsNone(mr_migrate)
            lc = validate_model_retirement_and_residency_lifecycle("gemini-4-neon", retirement_date_iso="2027-01-10", now_utc=datetime.datetime(2026, 12, 12, 0, 0))
            self.assertTrue(lc["valid"])

            # 6. Destructive wrappers (env -u / nice -n / sudo / git reset HEAD --hard), find -L, grep --regexp=, Path.home().rglob, no FP on Path("/")
            for bad_cmd in (
                "rm -r -f /var/data", "rm --recursive -f /var/data",
                "rm -rf /tmp/", "rm -rf /dev/shm/", "rm -rf /tmp/.", "rm -rf /tmp/./", "rm -rf /dev/shm/.",
                "env -u HOME rm -rf /var/data", "env -i rm -rf /var/data",
                "nice -n 10 rm -rf /var/data", "sudo -u root rm -rf /var/data",
                "git -C /repo reset --hard", "git reset HEAD --hard",
                "git -C /repo clean -fd", "git clean --force",
                "kubectl -n prod delete pod x", "bq --project_id=p rm ds",
            ):
                self.assertEqual(check_destructive("run_command", {"CommandLine": bad_cmd})["decision"], "force_ask", bad_cmd)
            for bad_scan in (
                "du -sh /", "env find / -name '*.py'", "find -L / -name '*.py'", "find -- / -name '*.py'",
                "grep -r secret / /tmp", "grep -r --regexp=secret /",
                "grep -r -efoo /", "grep -refoo /", "grep -r -edef /", "grep -r -efile /", "grep -redef /", "grep -r -fmy_f /",
                "python3 -c 'import os; list(os.walk(\"/\"))'",
                "python3 -c 'from pathlib import Path; list(Path.home().rglob(\"*.py\"))'",
            ):
                self.assertIsNotNone(check_unbounded_filesystem_scan(bad_scan), bad_scan)
            self.assertIsNone(check_unbounded_filesystem_scan("python3 -c 'from pathlib import Path; print(Path(\"/\"))'"))
            self.assertIsNone(check_destructive("run_command", {"CommandLine": "rm -rf /tmp/foo 2>/dev/null"}))

            # 7-8. R31 role/heredoc/python3.12/sed -Ei/trailing-space/Claude content & R11 empty TargetFile/file_path/backtick table IDs
            from hooks.rules.r31_hook_integrity_guard import check as check_r31
            from hooks.rules.rule_11_anonymization import check as check_r11
            self.assertEqual(check_r31("write_file", {"Path": "/home/u/memory/a.md", "Content": "x"}, {"role": "black-hat-goldfish"})["decision"], "deny")
            self.assertEqual(check_r31("write_file", {"Path": "src/hooks/stop_gate_lib/v421_calibration.py ", "Content": "x"})["decision"], "force_ask")
            self.assertEqual(check_r31("Write", {"file_path": "/home/u/memory/big.md", "content": "x" * (2 * 1024 * 1024 + 5)})["decision"], "deny")
            self.assertEqual(evaluate_memory_write_bounds_and_blind_edit_guard("Edit", {"file_path": "/tmp/memory/default/a.md", "new_string": "hi"}, truncated_memory_paths={"/tmp/memory/default/a.md"})["decision"], "deny")
            self.assertEqual(evaluate_memory_write_bounds_and_blind_edit_guard("MultiEdit", {"file_path": "/tmp/memory/default/a.md", "edits": [{"new_string": "hi"}]}, truncated_memory_paths={"/tmp/memory/default/a.md"})["decision"], "deny")
            self.assertEqual(check_r31("run_command", {"CommandLine": "python3.12 -c 'open(\"hooks.json\", \"w\")'"})["decision"], "force_ask")
            self.assertEqual(check_r31("run_command", {"CommandLine": "sed -Ei 's/a/b/' hooks.json"})["decision"], "force_ask")
            draft_f = os.path.join(tmp, "note.txt")
            pathlib.Path(draft_f).write_text("Subject: Architecture Review\n", encoding="utf-8")
            self.assertEqual(check_r11("write_file", {"TargetFile": "", "Path": draft_f, "Append": True, "Content": "See projects/123456789012/locations/us"})["decision"], "deny")
            self.assertEqual(check_r11("Write", {"file_path": os.path.join(tmp, "external_proposal.md"), "content": "| Project | `123456789012` |\n"})["decision"], "deny")

            # 10. #T5e nested usageMetadata + compaction reset + IMP-02 reset + IMP-07 strict AST (unquoted heredoc, aliases, FileIO, execvp)
            tf = os.path.join(tmp, "tr.jsonl")
            pathlib.Path(tf).write_text(
                '["not-a-dict", "promptTokenCount"]\n'
                + json.dumps({"usageMetadata": {"promptTokenCount": 490000}}) + "\n"
                + json.dumps({"content": "<CONTEXT_SUMMARY>"}) + "\n"
                + json.dumps({"usageMetadata": {"promptTokenCount": 50000}}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(assess_t5e_context_pressure(transcript_path=tf, model_name="gemini-4-neon")["effective_tokens"], 50000)
            self.assertIsNotNone(check_compaction_handoff_gate("edit_file", {}, [{"tool_calls": [{"name": "invoke_subagent", "args": {"TypeName": "self"}}]}] + [{"content": "<CONTEXT_SUMMARY>"} for _ in range(3)]))
            # IMP-01 Wave-3 pending PLANNER_RESPONSE & denied ERROR spawn exclusion
            gf_call = {"name": "invoke_subagent", "args": {"TypeName": "black-hat-goldfish"}}
            w3_pending = [
                {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [gf_call]},
                {"type": "GENERIC", "status": "DONE", "content": "cid1"},
                {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [gf_call]},
                {"type": "GENERIC", "status": "DONE", "content": "cid2"},
                {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [gf_call]},
                {"type": "GENERIC", "status": "ERROR", "content": "DENIED"},
                {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [gf_call]},
            ]
            self.assertIsNone(check_adversarial_wave_cap("invoke_subagent", {"TypeName": "black-hat-goldfish"}, w3_pending))
            for unsafe_py in (
                "python3 -c 'print(1)' > /tmp/out.txt",
                "python3 -c 'import subprocess; subprocess.run([\"rm\"])'",
                "python3 -c 'open(\"x\", **{\"mode\": \"w\"})'",
                "python3 -c 'f = open; f(\"x\", \"w\")'",
                "python3 -c 'import os; f = os.system; f(\"rm -rf /\")'",
                "python3 -c 'import os; os.execvp(\"rm\", [\"rm\"])'",
                "python3 -c 'from io import FileIO; FileIO(\"x\", \"w\")'",
                "python3 -c 'from pathlib import Path; Path(\"/tmp/x\").open(\"w\").write(\"pwn\")'",
                "python3 -c 'import io; io.open(\"/tmp/foo\", \"w\")'",
                "python3 -c 'import codecs; codecs.open(\"/tmp/foo\", \"w\")'",
                "python3 -c 'import gzip; gzip.open(\"/tmp/foo\", \"wb\")'",
                "python3 -c 'from pathlib import Path; fn = Path(\"/tmp/foo\").open; fn(\"w\")'",
                "python3 -c 'open(*(\"/tmp/x\", \"w\"))'",
                "python3 -c 'import os; list(map(os.system, [\"id\"]))'",
                "python3 -c 'import os; list(map(os.rename, [\"a\"], [\"b\"]))'",
                "python3 -c 'import os; list(map(os.replace, [\"a\"], [\"b\"]))'",
                "python3 -c 'from pathlib import Path; list(map(Path.touch, [Path(\"/tmp/x\")]))'",
                "python3 << EOF\nprint(\"$(rm -rf /)\")\nEOF",
                "python3 -B - << 'EOF'\n\"\"\"\nEOF\nid\n: \"\"\"\nEOF",
            ):
                self.assertFalse(goldfish_py_ast_allows_readonly(unsafe_py), unsafe_py)
            self.assertTrue(goldfish_py_ast_allows_readonly("python3 << 'EOF'\nimport json\nprint(json.dumps({'ok': True}))\nEOF"))

            # 11. C11 unsafe progs/chains (&, bash -c, env rm -rf), HIGH_RISK v421_calibration, C12e kwargs/attr, C15c 3-surface + code-fenced embed
            for bad_help in (
                "rm -f help", "chown -h a b", "git commit -m help", "ls --help\nrm -rf /",
                "echo $(rm -rf /) --help", "echo ok & rm -rf / --help",
                "bash -c 'rm -rf /' --help", "env rm -rf / --help",
            ):
                self.assertFalse(is_readonly_help_command(bad_help), bad_help)
            self.assertEqual(classify_risk_tier_v421(["src/hooks/stop_gate_lib/v421_calibration.py"], has_passing_local_tests=True)["tier"], "T4-Adversarial")
            self.assertFalse(audit_visual_cognitive_load_c15c([{"tool_calls": [{"name": "render_bar_chart"}]}], '<agent-embed src="file:///x.html"></agent-embed>')["passed"])
            self.assertTrue(audit_visual_cognitive_load_c15c([], '```html\n<agent-embed src="file:///x.html" height="300"></agent-embed>\n```')["passed"])

    def test_48b_issue8_surfacing_plain_text_and_checkpoint_compaction(self):
        """Regression for Issue #8: no raw <agent-embed>/<details> in PreInvocation; CHECKPOINT, cache_read_tokens & literal mentions."""
        from autonomy_engine.adaptive_surfacing_engine import format_pre_invocation_surfacing_lines

        with tempfile.TemporaryDirectory() as tmp:
            block = format_pre_invocation_surfacing_lines("Design a multi-region architecture topology", home_dir=tmp)
            self.assertNotIn("<agent-embed>", block)
            self.assertNotIn("<details>", block)
            self.assertIn("agent-embed widget", block)
            self.assertIn("collapsible details chapters", block)

            tf = os.path.join(tmp, "checkpoint_tr.jsonl")
            # 1. Pre-compaction: cache_read_tokens summed with input_tokens, cache_read-only line parsed,
            #    literal <CONTEXT_SUMMARY> in typed steps ignored, ERROR/RUNNING checkpoints ignored, bools/negatives ignored.
            pathlib.Path(tf).write_text(
                "\n".join([
                    json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": 3201, "cache_read_tokens": 509776}),
                    json.dumps({"type": "PLANNER_RESPONSE", "cache_read_tokens": 1000, "input_tokens": -500}),
                    json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": True, "cache_read_tokens": True, "promptTokenCount": True}),
                    json.dumps({"type": "GENERIC", "content": "Literal <CONTEXT_SUMMARY> in file read"}),
                    json.dumps({"type": "TOOL_RESPONSE", "content": "<CONTEXT_SUMMARY>"}),
                    json.dumps({"type": "TOOL_RESULT", "content": "<CONTEXT_SUMMARY>"}),
                    json.dumps({"type": "PLANNER_RESPONSE", "content": "Discussing <CONTEXT_SUMMARY>"}),
                    json.dumps({"type": "USER_INPUT", "content": "Fix <CONTEXT_SUMMARY> bug"}),
                    json.dumps({"type": "SYSTEM_MESSAGE", "content": "Rule mentioning <CONTEXT_SUMMARY>"}),
                    json.dumps({"type": "CHECKPOINT", "status": "ERROR", "input_tokens": 900000, "output_tokens": 200}),
                    json.dumps({"type": "CHECKPOINT", "status": "RUNNING", "output_tokens": 100}),
                    "not valid json <CONTEXT_SUMMARY>",
                ]) + "\n",
                encoding="utf-8",
            )
            pre = assess_t5e_context_pressure(transcript_path=tf, model_name="gemini-4-neon")
            self.assertEqual(pre["effective_tokens"], 512977)
            self.assertEqual(pre["compactions_count"], 0)
            self.assertEqual(pre["level"], "handoff_required")

            # 2. Trailing DONE CHECKPOINT resets eff_tokens to output_tokens (pre-compaction input_tokens does not overwrite)
            with open(tf, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "CHECKPOINT", "status": "DONE", "input_tokens": 511292, "cache_read_tokens": 2242, "output_tokens": 4806}) + "\n")
            post_cp = assess_t5e_context_pressure(transcript_path=tf, model_name="gemini-4-neon")
            self.assertEqual(post_cp["effective_tokens"], 4806)
            self.assertEqual(post_cp["compactions_count"], 1)
            self.assertEqual(post_cp["level"], "ok")

            # 3. Trailing CORTEX_STEP_TYPE_CHECKPOINT with bool/missing output_tokens resets to 0
            with open(tf, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"type": "CORTEX_STEP_TYPE_CHECKPOINT", "status": "CORTEX_STEP_STATUS_DONE", "output_tokens": True}) + "\n")
            post_cp2 = assess_t5e_context_pressure(transcript_path=tf, model_name="gemini-4-neon")
            self.assertEqual(post_cp2["effective_tokens"], 0)
            self.assertEqual(post_cp2["compactions_count"], 2)

            # 4. IMP-02 ignores typed literal mentions + ERROR/RUNNING checkpoints, blocks on 3 completed CHECKPOINTs
            false_entries = [
                {"type": t, "content": "<CONTEXT_SUMMARY>"}
                for t in ("GENERIC", "TOOL_RESPONSE", "TOOL_RESULT", "PLANNER_RESPONSE", "USER_INPUT", "SYSTEM_MESSAGE", "EPHEMERAL_MESSAGE")
            ] + [
                {"type": "CHECKPOINT", "status": "ERROR"},
                {"type": "CHECKPOINT", "status": "RUNNING"},
                {"type": "CHECKPOINT", "status": "DONE"},
                {"type": "CHECKPOINT", "status": "DONE"},
            ]
            self.assertIsNone(check_compaction_handoff_gate("edit_file", {}, false_entries))
            real_entries = [
                {"type": "CHECKPOINT", "status": "DONE"},
                {"type": "CORTEX_STEP_TYPE_CHECKPOINT", "status": "CORTEX_STEP_STATUS_DONE"},
                {"type": "CONTEXT_COMPACTION"},
            ]
            denied = check_compaction_handoff_gate("edit_file", {}, real_entries)
            self.assertIsNotNone(denied)
            self.assertEqual(denied["decision"], "deny")


if __name__ == "__main__":
    unittest.main(verbosity=2)
