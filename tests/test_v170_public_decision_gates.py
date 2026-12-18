#!/usr/bin/env python3
"""
Role: Clean-Room Regression Test Suite for v1.7.0 Opt-In Gemini Decision Gates & Surface 5 Output Reducer.
Purpose: Verifies every v1.7.0 public `gemini-decision-1` (`POST /v1beta/decisions`) capability
  hermetically using a local `http.server` mock with zero outbound internet calls:
  - Client wire contract (`noul`, `choice`, `score`), resilient response parsing, SHA-256 disk cache,
    30s fail-open circuit breaker, offline route guard, `gemini-3.5-flash-lite` REST fallback, and
    strict `AGY_DECISION_MODE=off` / unset `GEMINI_API_KEY` zero-HTTP guarantee.
  - Surface 5 (`posttool_output_reducer.py`): Hybrid anchor pinning (Head/Tail/Error/Traceback/diff/exit),
    recall-safe thresholds, lossless spooling, read/edit/Goldfish/Judge/Critic exclusions, `<4KB` & `<15%`
    skips, `post_edit_sanity_guard.py` preservation, and `overwriteResult` / Claude `additionalContext`.
  - Surface 1 (`kg_pre_invocation_hook.py`): Step-1 packed skill recovery & KG distractor pruning,
    per-session+prompt caching, and `0` calls on greetings or Steps `2..N`.
  - Surface 2 (`rule_11_anonymization.py`): Additive paraphrased PII, secret, or private telemetry deny
    strictly on local external `.md`/`.txt`/`.eml`/`.html` drafts with `0` calls on code edits.
  - Surface 3 (`v421_calibration.py` + `agent_stop_black_hat_gate.py`): Semantic stop rubric for
    verb-evading unverified completion claims and missing `(Breaks if: ...)` clauses without ever
    weakening deterministic `C1..C15c` gates.
  - Surface 4 (`context_handoff_and_jit.py`): Coalesced CLI error-recovery scoring on `PreInvocation`.
  - Security wiring: `PROTECTED_BASENAMES` (`r31_hook_integrity_guard.py`), `HIGH_RISK_PATH_RE`
    (`v421_calibration.py`), and `gemini-decision-1` GA model catalog acceptance.
How It Is Used: Executed via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v`.
"""

import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from typing import Any, Callable, Dict, List, Tuple

sys.dont_write_bytecode = True

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
for _p in (REPO_ROOT, SRC_DIR, os.path.join(SRC_DIR, "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from autonomy_engine.public_decision_client import (
    DecisionQuestion,
    PublicDecisionClient,
    get_shared_decision_client,
    is_decision_mode_enabled,
    parse_decision_response,
    validate_route_url,
)
from autonomy_engine.posttool_output_reducer import (
    EXCLUDED_TOOLS,
    is_anchor_line,
    is_excluded_agent,
    reduce_tool_output,
)
from hooks.context_handoff_and_jit import (
    consume_posttool_jit_relay,
    record_posttool_jit_signal,
    score_jit_recovery_signals,
)
from hooks.kg_pre_invocation_hook import semantic_recover_skills_and_prune_entities
from hooks.multi_harness_hook_adapter import adapt_post_tool_use
from hooks.rules.deprecated_models import ACTIVE_GA_MODEL_CATALOG, check as check_deprecated_models
from hooks.rules.r31_hook_integrity_guard import PROTECTED_BASENAMES, check as check_r31
from hooks.rules.rule_11_anonymization import check as check_r11, check_local_external_draft_sanitization
from hooks.sentinel_dispatch import evaluate_post_tool_call
from hooks.stop_gate_lib.v421_calibration import (
    HIGH_RISK_PATH_RE,
    audit_semantic_stop_rubric,
    classify_risk_tier_v421,
)
from hooks.agent_stop_black_hat_gate import evaluate as evaluate_stop_gate


class _LocalDecisionMockServer:
    """Hermetic loopback HTTP server simulating `/v1beta/decisions` and `:generateContent`."""

    def __init__(self, handler_fn: Callable[[str, Dict[str, str], Dict[str, Any]], Tuple[int, Dict[str, Any]]]) -> None:
        self.handler_fn = handler_fn
        self.requests: List[Dict[str, Any]] = []
        outer = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                body = json.loads(raw) if raw.strip() else {}
                headers = {k.lower(): v for k, v in self.headers.items()}
                outer.requests.append({"path": self.path, "headers": headers, "body": body})
                status, resp = outer.handler_fn(self.path, headers, body)
                encoded = json.dumps(resp).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self._server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}/v1beta/decisions"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "_LocalDecisionMockServer":
        self._thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self._server.shutdown()
        self._server.server_close()


class TestV170PublicDecisionGates(unittest.TestCase):
    def _with_env(self, overrides: Dict[str, Any]) -> Dict[str, Any]:
        prev = {}
        for k, v in overrides.items():
            prev[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = str(v)
        return prev

    def _restore_env(self, prev: Dict[str, Any]) -> None:
        for k, v in prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_49_public_decision_client_wire_contract_cache_fallback_and_breaker(self):
        """Verifies client noul/choice/score, cache hits, 429/5xx fallback, 30s breaker, offline guard, and default-off 0-HTTP."""
        state = {"mode": "ok", "sleep_s": 0.0}

        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            if state["sleep_s"] > 0:
                time.sleep(state["sleep_s"])
            if path.endswith("/v1beta/decisions"):
                if state["mode"] == "429":
                    return 429, {"error": "rate limited"}
                if state["mode"] == "503":
                    return 503, {"error": "backend unavailable"}
                return 200, {
                    "results": {
                        "q_n": {"type": "noul", "true_probability": 0.91, "confidence": 0.97},
                        "q_c": {"type": "choice", "selected": "finops-focus-auditor", "confidence": 0.93},
                        "q_s": {"type": "score", "expected_score": 0.77, "confidence": 0.89},
                    },
                    "usageMetadata": {"promptTokenCount": 55, "candidatesTokenCount": 0, "totalTokenCount": 55},
                }
            if ":generateContent" in path:
                inner = {"answers": {"q_fb": {"type": "noul", "probability": 0.84, "confidence": 0.91}}}
                return 200, {
                    "candidates": [{"content": {"parts": [{"text": json.dumps(inner)}]}}],
                    "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 14, "totalTokenCount": 54},
                }
            return 404, {"error": "not_found"}

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            # 1. Opt-in default off + unset GEMINI_API_KEY -> zero HTTP calls
            self.assertFalse(is_decision_mode_enabled({}))
            self.assertFalse(is_decision_mode_enabled({"AGY_DECISION_MODE": "off", "GEMINI_API_KEY": "k"}))
            self.assertFalse(is_decision_mode_enabled({"AGY_DECISION_MODE": "live", "GEMINI_API_KEY": ""}))
            self.assertTrue(is_decision_mode_enabled({"AGY_DECISION_MODE": "hybrid", "GEMINI_API_KEY": "k"}))

            off_c = PublicDecisionClient(api_key="k", mode="off", base_url=srv.base_url, cache_dir=tmp)
            r_off = off_c.decide("hello", [DecisionQuestion("q_n", "noul", "Yes?")])
            self.assertFalse(r_off.ok)
            self.assertEqual(r_off.source, "disabled")
            self.assertEqual(len(srv.requests), 0)

            nokey_c = PublicDecisionClient(api_key="", mode="live", base_url=srv.base_url, cache_dir=tmp)
            r_nokey = nokey_c.decide("hello", [DecisionQuestion("q_n", "noul", "Yes?")])
            self.assertFalse(r_nokey.ok)
            self.assertEqual(r_nokey.source, "disabled")
            self.assertEqual(len(srv.requests), 0)

            # 2. Offline & plaintext scheme route guard
            ok_off, err_off = validate_route_url(
                "https://generativelanguage.googleapis.com/v1beta/decisions",
                {"AGY_DECISION_OFFLINE": "1"},
            )
            self.assertFalse(ok_off)
            self.assertIn("offline", err_off)
            ok_http, err_http = validate_route_url("http://example.com/v1beta/decisions", {})
            self.assertFalse(ok_http)
            self.assertIn("plaintext_http", err_http)

            # 3. Packed noul/choice/score + resilient parsing + header verification + disk cache hit
            client = PublicDecisionClient(
                api_key="demo-key-123",
                mode="live",
                base_url=srv.base_url,
                fallback_model="gemini-3.5-flash-lite",
                cache_dir=tmp,
            )
            qs = [
                DecisionQuestion("q_n", "noul", "Confirm?"),
                DecisionQuestion("q_c", "choice", "Pick skill", {"finops-focus-auditor": "billing", "other": "none"}),
                DecisionQuestion("q_s", "score", "Urgency", {"low": "0", "high": "1"}),
            ]
            r1 = client.decide("Analyze cloud CUD spend", qs)
            self.assertTrue(r1.ok)
            self.assertEqual(r1.source, "live")
            self.assertFalse(r1.cache_hit)
            self.assertEqual(r1.answers["q_n"].probability, 0.91)
            self.assertEqual(r1.answers["q_c"].selected, "finops-focus-auditor")
            self.assertEqual(r1.answers["q_s"].score, 0.77)
            self.assertEqual(r1.usage_metadata.get("totalTokenCount"), 55)
            self.assertEqual(srv.requests[0]["headers"].get("x-goog-api-key"), "demo-key-123")
            self.assertEqual(srv.requests[0]["body"]["model"], "gemini-decision-1")

            r2 = client.decide("Analyze cloud CUD spend", qs)
            self.assertTrue(r2.ok)
            self.assertTrue(r2.cache_hit)
            self.assertEqual(r2.source, "cache")
            self.assertEqual(len(srv.requests), 1)

            # 4. 429 triggers optional gemini-3.5-flash-lite generateContent fallback
            state["mode"] = "429"
            r_fb = client.decide("Rate-limited context", [DecisionQuestion("q_fb", "noul", "Fallback?")], use_cache=False)
            self.assertTrue(r_fb.ok)
            self.assertEqual(r_fb.source, "fallback")
            self.assertEqual(r_fb.model, "gemini-3.5-flash-lite")
            self.assertEqual(r_fb.answers["q_fb"].probability, 0.84)

            # 5. Timeout / 503 without fallback trips 30s fail-open circuit breaker
            state["mode"] = "503"
            no_fb = PublicDecisionClient(
                api_key="demo-key-123",
                mode="live",
                base_url=srv.base_url,
                fallback_model="",
                timeout_s=0.5,
                cache_dir=tmp,
            )
            before_cnt = len(srv.requests)
            r_fail = no_fb.decide("Fail 1", [DecisionQuestion("q1", "noul", "Fail?")], use_cache=False)
            self.assertFalse(r_fail.ok)
            self.assertEqual(r_fail.source, "error")
            r_open = no_fb.decide("Fail 2", [DecisionQuestion("q2", "noul", "Skip?")], use_cache=False)
            self.assertFalse(r_open.ok)
            self.assertEqual(r_open.source, "circuit_open")
            self.assertEqual(len(srv.requests), before_cnt + 1)

            # Resilient parser sanity on bare score/top_option variants
            parsed_alt, _ = parse_decision_response(
                {"answers": {"a": {"type": "noul", "probability": 0.2}, "b": {"type": "choice", "top_option": "x"}}},
                {"a": "noul", "b": "choice"},
            )
            self.assertEqual(parsed_alt["a"].probability, 0.2)
            self.assertEqual(parsed_alt["b"].selected, "x")

    def test_50_surface5_posttool_reducer_anchors_spool_exclusions_and_adapter(self):
        """Verifies Surface 5 hybrid anchor pinning, recall safety, lossless spool, exclusions, sanity guard, and adapters."""
        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            answers = {}
            for idx, qid in enumerate((body.get("questions") or {}).keys()):
                if idx == 0:
                    answers[qid] = {"type": "noul", "probability": 0.88, "confidence": 0.95}  # keep (high p)
                elif idx == 1:
                    answers[qid] = {"type": "noul", "probability": 0.10, "confidence": 0.55}  # keep (low confidence recall safety!)
                else:
                    answers[qid] = {"type": "noul", "probability": 0.05, "confidence": 0.96}  # drop (unless anchor)
            return 200, {"answers": answers}

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            lines = [f"HEAD-{i:02d} boot sequence ok" for i in range(20)]
            for i in range(180):
                if i == 90:
                    lines.append("Traceback (most recent call last):")
                elif i == 91:
                    lines.append("AssertionError: checksum mismatch at block 42")
                elif i == 110:
                    lines.append("@@ -12,4 +12,5 @@ def verify():")
                elif i == 130:
                    lines.append("Command exited with code 2")
                else:
                    lines.append(f"DEBUG noise record {i:03d} payload=" + ("a" * 55))
            lines.extend([f"TAIL-{i:02d} runner summary" for i in range(20)])
            raw_big = "\n".join(lines)
            self.assertGreater(len(raw_big.encode("utf-8")), 10_000)

            env_on = {
                "AGY_DECISION_MODE": "live",
                "GEMINI_API_KEY": "test-key",
                "AGY_DECISION_BASE_URL": srv.base_url,
                "AGY_CACHE_DIR": tmp,
            }
            # 1. End-to-end via sentinel_dispatch.evaluate_post_tool_call + multi_harness_hook_adapter (Antigravity + Claude)
            prev = self._with_env(env_on)
            try:
                agy_out = adapt_post_tool_use(
                    {
                        "hookEventName": "PostToolUse",
                        "conversationId": "cid-surf5",
                        "lastUserInput": "Debug failing checksum test",
                        "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest -vv"}},
                        "result": raw_big,
                    },
                    harness="antigravity",
                )
                self.assertEqual(set(agy_out.keys()), {"overwriteResult"})
                reduced_txt = agy_out["overwriteResult"]
                self.assertIn("HEAD-00 boot sequence ok", reduced_txt)
                self.assertIn("TAIL-19 runner summary", reduced_txt)
                self.assertIn("Traceback (most recent call last):", reduced_txt)
                self.assertIn("AssertionError: checksum mismatch at block 42", reduced_txt)
                self.assertIn("@@ -12,4 +12,5 @@ def verify():", reduced_txt)
                self.assertIn("Command exited with code 2", reduced_txt)
                self.assertIn("Reduced via gemini-decision-1:", reduced_txt)
                self.assertIn("full verbatim output saved at ", reduced_txt)
                # Extract spool path and confirm 100% lossless verbatim match
                spool_path = reduced_txt.split("full verbatim output saved at ", 1)[1].rstrip("]\n ")
                self.assertTrue(os.path.isfile(spool_path))
                self.assertEqual(pathlib.Path(spool_path).read_text(encoding="utf-8"), raw_big)
                # Chunk 1 had low confidence (0.55 < 0.70), so recall safety kept its lines too
                self.assertIn("DEBUG noise record 000", reduced_txt)

                # Claude Code harness receives additionalContext
                cl_out = adapt_post_tool_use(
                    {
                        "session_id": "cl-surf5",
                        "tool_name": "Bash",
                        "tool_input": {"command": "pytest -vv"},
                        "tool_response": raw_big,
                    },
                    harness="claude",
                )
                self.assertEqual(cl_out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
                self.assertIn("Reduced via gemini-decision-1:", cl_out["hookSpecificOutput"]["additionalContext"])

                # 2. Strict exclusions: all read/edit tools + Goldfish/Judge/Critic make ZERO new HTTP calls
                req_before = len(srv.requests)
                for ex_tool in sorted(EXCLUDED_TOOLS):
                    res_ex = reduce_tool_output(raw_big, tool_name=ex_tool, env=env_on, cache_dir=tmp)
                    self.assertFalse(res_ex["reduced"], f"Excluded tool must not be reduced: {ex_tool}")
                for ex_agent in ("black-hat-goldfish", "black-hat-judge", "black-hat-critic"):
                    res_ag = reduce_tool_output(raw_big, tool_name="run_command", agent_name=ex_agent, env=env_on, cache_dir=tmp)
                    self.assertFalse(res_ag["reduced"], f"Verification subagent must not be reduced: {ex_agent}")
                # Below 4096 bytes skipped
                res_small = reduce_tool_output("small output\n" * 20, tool_name="run_command", env=env_on, cache_dir=tmp)
                self.assertFalse(res_small["reduced"])
                self.assertEqual(res_small["reason"], "below_min_bytes")
                self.assertEqual(len(srv.requests), req_before)

                # 3. Post-edit Python sanity guard strictly preserved on edit tools
                bad_py = os.path.join(tmp, "broken_typing.py")
                pathlib.Path(bad_py).write_text("def f(x: List[int]):\n    return x\n", encoding="utf-8")
                py_res = evaluate_post_tool_call({
                    "hookEventName": "PostToolUse",
                    "toolCall": {"name": "write_file", "args": {"Path": bad_py}},
                    "result": "ok",
                })
                self.assertIn("MISSING_TYPING_IMPORT", py_res.get("overwriteResult", ""))
            finally:
                self._restore_env(prev)

            # 4. Savings < 15% skips overwrite
            def _keep_all_handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
                return 200, {
                    "answers": {qid: {"type": "noul", "probability": 0.95, "confidence": 0.99} for qid in (body.get("questions") or {})}
                }

            with _LocalDecisionMockServer(_keep_all_handler) as srv_all:
                c_all = PublicDecisionClient(api_key="k", mode="live", base_url=srv_all.base_url, cache_dir=tmp)
                res_low = reduce_tool_output(raw_big, tool_name="run_command", client=c_all, cache_dir=tmp)
                self.assertFalse(res_low["reduced"])
                self.assertEqual(res_low["reason"], "savings_below_15pct")

    def test_51_surface1_pre_invocation_skill_recovery_and_entity_pruning(self):
        """Verifies Surface 1 Step-1 packed choice+noul skill recovery, entity pruning, caching, and greeting/step>=2 skip."""
        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            return 200, {
                "answers": {
                    "skill_recovery": {"type": "choice", "top_option": "finops-focus-auditor", "confidence": 0.94},
                    "ent_0": {"type": "noul", "probability": 0.92, "confidence": 0.96},
                    "ent_1": {"type": "noul", "probability": 0.08, "confidence": 0.94},
                }
            }

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            env = {
                "AGY_DECISION_MODE": "hybrid",
                "GEMINI_API_KEY": "test-key",
                "AGY_DECISION_BASE_URL": srv.base_url,
                "AGY_CACHE_DIR": tmp,
            }
            entities = [
                {"id": "proj:cloud_spend", "label": "Cloud Spend Ledger", "description": "Quarterly compute commitments"},
                {"id": "doc:unrelated_lunch", "label": "Office Menu", "description": "Cafeteria schedule"},
            ]
            # 1. Greetings & Step >= 2 make ZERO HTTP calls
            _, _, m_hi = semantic_recover_skills_and_prune_entities("hello!", [], entities, session_id="s1", invocation_num=1, env=env)
            self.assertFalse(m_hi["called"])
            _, _, m_step2 = semantic_recover_skills_and_prune_entities(
                "Compare annual compute commitments and discount utilization across regions",
                [],
                entities,
                session_id="s1",
                invocation_num=2,
                env=env,
            )
            self.assertFalse(m_step2["called"])
            self.assertEqual(len(srv.requests), 0)

            # 2. Step-1 substantive prompt recovers finops-focus-auditor and prunes distractor ent_1
            skills_1, ents_1, meta_1 = semantic_recover_skills_and_prune_entities(
                "Compare annual compute commitments and discount utilization across regions",
                [],
                entities,
                session_id="s-unique-1",
                invocation_num=1,
                env=env,
            )
            self.assertTrue(meta_1["called"])
            self.assertIn("finops-focus-auditor", [s[0] for s in skills_1])
            self.assertEqual([e["id"] for e in ents_1], ["proj:cloud_spend"])
            self.assertEqual(len(srv.requests), 1)

            # 3. Same session+prompt hits cache (0 extra HTTP calls)
            skills_2, ents_2, meta_2 = semantic_recover_skills_and_prune_entities(
                "Compare annual compute commitments and discount utilization across regions",
                [],
                entities,
                session_id="s-unique-1",
                invocation_num=1,
                env=env,
            )
            self.assertTrue(meta_2.get("cache_hit"))
            self.assertEqual([s[0] for s in skills_2], [s[0] for s in skills_1])
            self.assertEqual([e["id"] for e in ents_2], ["proj:cloud_spend"])
            self.assertEqual(len(srv.requests), 1)

    def test_52_surface2_pretool_external_draft_semantic_deny_and_code_exempt(self):
        """Verifies Surface 2 semantic leak deny on external drafts when regexes pass, with 0 calls on code edits."""
        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            return 200, {
                "answers": {
                    "paraphrased_pii_or_secret": {"type": "noul", "probability": 0.91, "confidence": 0.95},
                    "private_internal_exposure": {"type": "noul", "probability": 0.15, "confidence": 0.90},
                }
            }

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            env = {
                "AGY_DECISION_MODE": "live",
                "GEMINI_API_KEY": "test-key",
                "AGY_DECISION_BASE_URL": srv.base_url,
                "AGY_CACHE_DIR": tmp,
            }
            prev = self._with_env(env)
            try:
                # 1. Code edit makes ZERO HTTP calls
                code_res = check_r11("write_file", {"Path": os.path.join(tmp, "external_helper.py"), "Content": "print('ok')\n"})
                self.assertIsNone(code_res)
                self.assertEqual(len(srv.requests), 0)

                # 2. Local external draft with no deterministic regex leak triggers semantic deny
                draft_path = os.path.join(tmp, "customer_outreach.md")
                draft_txt = "Dear Partner,\nOur internal private token starts with secret-alpha and telemetry shows 99% pool load."
                deny_res = check_local_external_draft_sanitization(draft_path, draft_txt, env=env)
                self.assertIsNotNone(deny_res)
                self.assertEqual(deny_res["decision"], "deny")
                self.assertIn("Semantic External Draft Sanitization", deny_res["reason"])
                self.assertEqual(len(srv.requests), 1)
            finally:
                self._restore_env(prev)

            # 3. Default off mode makes ZERO HTTP calls on the same draft
            off_res = check_local_external_draft_sanitization(
                os.path.join(tmp, "customer_outreach.md"),
                "Dear Partner, clean prose.",
                env={"AGY_DECISION_MODE": "off"},
            )
            self.assertIsNone(off_res)
            self.assertEqual(len(srv.requests), 1)

    def test_53_surface3_stop_semantic_rubric_and_deterministic_preservation(self):
        """Verifies Surface 3 semantic stop rubric (evasive completion & missing Breaks if) without weakening deterministic gates."""
        flags = {"evasive": 0.92, "missing_breaks": 0.10}

        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            ans = {}
            for qid in (body.get("questions") or {}):
                if qid == "evasive_completion_claim":
                    ans[qid] = {"type": "noul", "probability": flags["evasive"], "confidence": 0.95}
                else:
                    ans[qid] = {"type": "noul", "probability": flags["missing_breaks"], "confidence": 0.95}
            return 200, {"answers": ans}

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            env = {
                "AGY_DECISION_MODE": "live",
                "GEMINI_API_KEY": "test-key",
                "AGY_DECISION_BASE_URL": srv.base_url,
                "AGY_CACHE_DIR": tmp,
            }
            # 1. Direct audit_semantic_stop_rubric catches verb-evading completion claim
            r_ev = audit_semantic_stop_rubric(
                "Everything on the parser side is squared away now and ready to roll.",
                has_verification_proof=False,
                env=env,
            )
            self.assertTrue(r_ev["called"])
            self.assertFalse(r_ev["passed"])
            self.assertTrue(r_ev["evasive_completion_claim"])

            # 2. Catches missing (Breaks if: ...) option clause
            flags["evasive"] = 0.05
            flags["missing_breaks"] = 0.93
            r_opt = audit_semantic_stop_rubric(
                "Option 1 (Recommended): Use Redis.\nOption 2: Use Memcached.\nWhich option should I run? [1/2]",
                has_verification_proof=True,
                env=env,
            )
            self.assertTrue(r_opt["called"])
            self.assertFalse(r_opt["passed"])
            self.assertTrue(r_opt["missing_breaks_if"])

            # 3. End-to-end Stop gate blocks verb-evading completion claim in live mode
            flags["evasive"] = 0.94
            flags["missing_breaks"] = 0.05
            tr_path = os.path.join(tmp, "transcript.jsonl")
            pathlib.Path(tr_path).write_text(
                json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Implement the parser fix now."}) + "\n"
                + json.dumps({"type": "PLANNER_RESPONSE", "content": "Everything on the parser side is squared away now."}) + "\n",
                encoding="utf-8",
            )
            prev = self._with_env(env)
            try:
                stop_ev = evaluate_stop_gate({"transcriptPath": tr_path, "agentName": "main"})
                self.assertEqual(stop_ev["decision"], "continue")
                self.assertEqual(stop_ev.get("claim"), "semantic verb-evading completion claim")

                # 4. Deterministic gate is NEVER weakened when semantic rubric says all-clear
                flags["evasive"] = 0.02
                flags["missing_breaks"] = 0.02
                durable_target = os.path.join(REPO_ROOT, "src", "autonomy_engine", "public_decision_client.py")
                tr_mut = os.path.join(tmp, "transcript_mut.jsonl")
                pathlib.Path(tr_mut).write_text(
                    json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Edit public_decision_client.py"}) + "\n"
                    + json.dumps({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_file", "args": {"Path": durable_target}}]}) + "\n"
                    + json.dumps({"type": "PLANNER_RESPONSE", "content": "Updated public_decision_client.py."}) + "\n",
                    encoding="utf-8",
                )
                stop_det = evaluate_stop_gate({"transcriptPath": tr_mut, "agentName": "main"})
                self.assertEqual(stop_det["decision"], "continue")
            finally:
                self._restore_env(prev)

    def test_54_surface4_jit_relay_scoring_and_security_lists(self):
        """Verifies Surface 4 JIT relay scoring, r31/v421 security hardening lists, GA model catalog, and CLI self-tests."""
        def _handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            return 200, {
                "answers": {
                    "jit_0": {"type": "score", "expected_score": 0.15, "confidence": 0.92},  # filtered noise
                    "jit_1": {"type": "score", "expected_score": 0.94, "confidence": 0.96},  # top priority
                }
            }

        with _LocalDecisionMockServer(_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            env = {
                "AGY_DECISION_MODE": "live",
                "GEMINI_API_KEY": "test-key",
                "AGY_DECISION_BASE_URL": srv.base_url,
                "AGY_CACHE_DIR": tmp,
            }
            cid = f"cid-jit-v170-{os.getpid()}"
            prev = self._with_env({"AGY_CACHE_DIR": tmp})
            try:
                record_posttool_jit_signal(cid, "run_command", "error: unrecognized arguments: --legacy")
                record_posttool_jit_signal(cid, "run_command", "PERMISSION_DENIED: missing IAM role")
                relay_txt = consume_posttool_jit_relay(cid, prompt_text="Fix IAM deploy error", env=env)
                self.assertIn("ERR_PERMISSION_DENIED", relay_txt)
                self.assertIn("priority=0.94", relay_txt)
                self.assertNotIn("ERR_CLI_UNRECOGNIZED_FLAG", relay_txt)

                # Off mode makes zero calls and preserves original signals
                scored_off = score_jit_recovery_signals(
                    [{"code": "ERR_MODULE_NOT_FOUND", "hint": "check path"}],
                    env={"AGY_DECISION_MODE": "off"},
                )
                self.assertEqual(len(scored_off), 1)
                self.assertNotIn("recovery_score", scored_off[0])
            finally:
                self._restore_env(prev)

        # Security lists: PROTECTED_BASENAMES (r31) + HIGH_RISK_PATH_RE (v421)
        for mod_name in ("public_decision_client.py", "posttool_output_reducer.py"):
            self.assertIn(mod_name, PROTECTED_BASENAMES)
            r31_res = check_r31("edit_file", {"Path": f"src/autonomy_engine/{mod_name}", "Replacement": "pass"})
            self.assertIsNotNone(r31_res)
            self.assertEqual(r31_res["decision"], "force_ask")
            self.assertIsNotNone(HIGH_RISK_PATH_RE.search(f"src/autonomy_engine/{mod_name}"))
            tier = classify_risk_tier_v421([f"src/autonomy_engine/{mod_name}"], has_passing_local_tests=True)
            self.assertEqual(tier["tier"], "T4-Adversarial")
            self.assertFalse(tier["nl4_fast_path_eligible"])

        # Active GA Model Catalog includes gemini-decision-1 and passes Rule 28
        self.assertIn("gemini-decision-1", ACTIVE_GA_MODEL_CATALOG["decision"])
        self.assertIsNone(check_deprecated_models("write_file", {"Content": 'model = "gemini-decision-1"'}))

        # Both new module --self-test CLIs exit 0 with PASS
        for rel in ("src/autonomy_engine/public_decision_client.py", "src/autonomy_engine/posttool_output_reducer.py"):
            proc = subprocess.run(
                [sys.executable, "-B", os.path.join(REPO_ROOT, rel), "--self-test"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(proc.stdout)["verdict"], "PASS", rel)

    def test_55_adversarial_hardening_secret_scrub_no_network_surrogates_anchors_and_roles(self):
        """Verifies API-key scrubbing (truncation/quoted/JSON/urlenc), NO_NETWORK precedence, surrogates/bad-dir, snake_case anchors, create_file & roles."""
        fake_key = "sec+key/with=chars&more"

        def _echo_403_handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            echoed = headers.get("x-goog-api-key", "")
            q = (body.get("input") or "")
            if "trunc240" in q:
                pad = "p" * 215
                return 403, {"detail": f"{pad}AIzaSyAdvProbeSecret9876543210XYZ"}
            if "quoted_hdr" in q:
                return 403, {
                    "hdr1": 'x-goog-api-key: "plain-quoted-secret-999"',
                    "x-goog-api-key": "json-secret-888",
                    "lower_enc": "sec%2bkey%2fwith%3dchars%26more",
                }
            return 403, {"error": f"denied for key={echoed} and token AIzaSyDemoFakeToken1234567890abcd"}

        with _LocalDecisionMockServer(_echo_403_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            # 1a. Echoed 403 error scrubs both literal api_key and AIza... pattern from DecisionResult.error and breaker file
            c = PublicDecisionClient(api_key=fake_key, mode="live", base_url=srv.base_url, cache_dir=tmp)
            res = c.decide("check secret scrub", [DecisionQuestion("q1", "noul", "Yes?")], use_cache=False)
            self.assertFalse(res.ok)
            self.assertNotIn(fake_key, res.error)
            self.assertNotIn("AIzaSyDemoFakeToken1234567890abcd", res.error)
            self.assertIn("[REDACTED_API_KEY]", res.error)
            breaker_files = list((pathlib.Path(tmp) / "public_decision_cache").glob("breaker_*.json"))
            self.assertEqual(len(breaker_files), 1)
            breaker_txt = breaker_files[0].read_text(encoding="utf-8")
            self.assertNotIn(fake_key, breaker_txt)
            self.assertNotIn("AIzaSyDemoFakeToken1234567890abcd", breaker_txt)
            self.assertIn("[REDACTED_API_KEY]", breaker_txt)

            # 1b. Offset-240 truncation does NOT leak truncated AIza... prefix
            c.reset_breaker()
            res_t = c.decide("trunc240 probe", [DecisionQuestion("q1", "noul", "Yes?")], use_cache=False)
            self.assertFalse(res_t.ok)
            self.assertNotIn("AIzaSyAdvProbe", res_t.error)
            self.assertIn("[REDACTED_API_KEY]", res_t.error)

            # 1c. Quoted/JSON x-goog-api-key headers & lowercase percent-encoded key fully scrubbed in error + breaker
            c.reset_breaker()
            res_q = c.decide("quoted_hdr probe", [DecisionQuestion("q1", "noul", "Yes?")], use_cache=False)
            self.assertFalse(res_q.ok)
            breaker_txt_q = breaker_files[0].read_text(encoding="utf-8")
            for leaked_tok in ("plain-quoted-secret-999", "json-secret-888", "sec%2bkey%2fwith%3dchars%26more"):
                self.assertNotIn(leaked_tok, res_q.error)
                self.assertNotIn(leaked_tok, breaker_txt_q)

            # 2. get_shared_decision_client honors NO_NETWORK=1 even when AGY_DECISION_OFFLINE="0" or "false"
            base_env = {
                "AGY_DECISION_MODE": "live",
                "GEMINI_API_KEY": fake_key,
                "AGY_DECISION_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/decisions",
                "AGY_CACHE_DIR": tmp,
            }
            c_online = get_shared_decision_client(env=dict(base_env, NO_NETWORK="0"))
            c_offline = get_shared_decision_client(env=dict(base_env, AGY_DECISION_OFFLINE="0", NO_NETWORK="1"))
            self.assertIsNot(c_online, c_offline)
            r_offline = c_offline.decide("offline test", [DecisionQuestion("q1", "noul", "Yes?")], use_cache=False)
            self.assertFalse(r_offline.ok)
            self.assertEqual(r_offline.source, "offline")
            ok_mixed, _ = validate_route_url(
                "https://generativelanguage.googleapis.com/v1beta/decisions",
                {"AGY_DECISION_OFFLINE": "false", "NO_NETWORK": "1"},
            )
            self.assertFalse(ok_mixed)

            # 3. Surface 5 handles lone UTF-16 surrogates, unwritable/regular-file cache_dir, *Error & snake_case exit anchors
            def _drop_all(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
                return 200, {
                    "answers": {qid: {"type": "noul", "probability": 0.05, "confidence": 0.96} for qid in (body.get("questions") or {})}
                }

            with _LocalDecisionMockServer(_drop_all) as srv_drop:
                c_drop = PublicDecisionClient(api_key="k", mode="live", base_url=srv_drop.base_url, cache_dir=tmp)
                lines = [f"HEAD {i}" for i in range(20)]
                lines.extend([f"DEBUG surrogate line {i} \ud800 " + ("x" * 60) for i in range(120)])
                lines[60] = "FileNotFoundError: missing config.yaml"
                lines[65] = "ModuleNotFoundError: No module named 'demo_pkg'"
                lines[70] = "ZeroDivisionError: division by zero"
                lines[75] = "PermissionError: [Errno 13] Permission denied"
                lines[80] = "exit_code=1"
                lines[82] = "exit_status: 2"
                lines[84] = "return_code=1"
                lines.extend([f"TAIL {i}" for i in range(20)])
                raw_surrogate = "\n".join(lines)

                # Regular file passed as cache_dir fails open cleanly
                not_a_dir = pathlib.Path(tmp) / "regular_file_cache"
                not_a_dir.write_text("blocker", encoding="utf-8")
                res_bad_dir = reduce_tool_output(
                    raw_surrogate,
                    tool_name="run_command",
                    client=c_drop,
                    cache_dir=str(not_a_dir),
                )
                self.assertFalse(res_bad_dir["reduced"])
                self.assertTrue(res_bad_dir["reason"].startswith("spool_dir_unavailable:"))

                # Valid cache_dir reduces surrogate payload safely and pins all *Error & snake_case exit anchors
                res_ok = reduce_tool_output(
                    raw_surrogate,
                    tool_name="run_command",
                    client=c_drop,
                    cache_dir=tmp,
                )
                self.assertTrue(res_ok["reduced"])
                out_txt = res_ok["overwriteResult"]
                for err_tok in (
                    "FileNotFoundError:",
                    "ModuleNotFoundError:",
                    "ZeroDivisionError:",
                    "PermissionError:",
                    "exit_code=1",
                    "exit_status: 2",
                    "return_code=1",
                ):
                    self.assertIn(err_tok, out_txt)
                    self.assertTrue(is_anchor_line(err_tok))

                # create_file excluded case-insensitively
                self.assertIn("create_file", EXCLUDED_TOOLS)
                res_cf = reduce_tool_output(raw_surrogate, tool_name="CREATE_FILE", client=c_drop, cache_dir=tmp)
                self.assertFalse(res_cf["reduced"])
                self.assertEqual(res_cf["reason"], "excluded_tool")

            # 4. Underscore / spaced / suffixed verification subagent role strings strictly excluded
            for role_variant in (
                "Black_Hat_Goldfish [SHARD:adversary]",
                "⏳ Checking Results (1/2): Black_Hat_Goldfish",
                "Black Hat Judge (Final)",
                "black_hat_critic_v2",
            ):
                self.assertTrue(is_excluded_agent(role_variant), role_variant)
                self.assertTrue(is_excluded_agent("", {"role": role_variant}), role_variant)

    def test_56_issue7_live_wire_format_noul_score_criteria_and_usage(self):
        """Regression for Issue #7: noul key, score criteria list (incl. Mapping & >1000 batches), and top-level usage."""
        seen_criteria = []

        def _strict_handler(path: str, headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            if not path.endswith("/v1beta/decisions"):
                return 404, {"error": "not_found"}
            answers = {}
            for qid, qdef in (body.get("questions") or {}).items():
                qt = qdef.get("type")
                if qt == "score":
                    crit = qdef.get("criteria")
                    if not isinstance(crit, list):
                        return 400, {"error": "score criteria must be a list of strings"}
                    seen_criteria.append(crit)
                    answers[qid] = {"type": "score", "score": 0.62, "confidence": 0.88}
                elif qt == "choice":
                    if not isinstance(qdef.get("criteria"), dict):
                        return 400, {"error": "choice criteria must be a dict"}
                    answers[qid] = {"type": "choice", "choice": next(iter(qdef["criteria"])), "confidence": 0.91}
                else:
                    answers[qid] = {"type": "noul", "noul": 0.977, "confidence": 0.977}
            return 200, {
                "answers": answers,
                "usage": {"total_input_tokens": 120, "total_output_tokens": 0, "total_tokens": 120, "cached": True},
            }

        with _LocalDecisionMockServer(_strict_handler) as srv, tempfile.TemporaryDirectory() as tmp:
            client = PublicDecisionClient(api_key="test-key", mode="live", base_url=srv.base_url, cache_dir=tmp)
            qs = [
                DecisionQuestion("n1", "noul", "Action needed?"),
                DecisionQuestion("c1", "choice", "Kind?", {"reply": "Reply", "other": "Other"}),
                DecisionQuestion("s_map", "score", "Urgency", {"low": "Noise", "high": "Blocker"}),
                DecisionQuestion("s_seq", "score", "Severity", ["Low", "High"]),
                DecisionQuestion("n_crit", "noul", "Guided?", {"true_description": "Yes", "false_description": "No"}),
            ]
            res = client.decide("Incoming request", qs, use_cache=False)
            self.assertTrue(res.ok, res.error)
            self.assertAlmostEqual(res.answers["n1"].probability, 0.977)
            self.assertEqual(res.answers["c1"].selected, "reply")
            self.assertAlmostEqual(res.answers["s_map"].score, 0.62)
            self.assertAlmostEqual(res.answers["s_seq"].score, 0.62)
            self.assertEqual(res.usage_metadata.get("total_input_tokens"), 120)
            self.assertEqual(res.usage_metadata.get("total_output_tokens"), 0)
            self.assertIn(["low: Noise", "high: Blocker"], seen_criteria)
            self.assertIn(["Low", "High"], seen_criteria)

            # Raw Mapping caller with score dict & score list + noul=0.0 falsy preservation + nested protojson noul
            raw_res = client.decide(
                "Raw mapping",
                {
                    "sm": {"type": "score", "instructions": "Rate", "criteria": {"0": "Bad", "1": "Good"}},
                    "sl": {"type": "score", "instructions": "Rate", "criteria": ("Bad", "Good")},
                },
                use_cache=False,
            )
            self.assertTrue(raw_res.ok, raw_res.error)
            self.assertIn(["0: Bad", "1: Good"], seen_criteria)
            self.assertIn(["Bad", "Good"], seen_criteria)

            # Reject bare string criteria (must not split into characters) and blank-only score levels
            bad_str = client.decide("x", [DecisionQuestion("b", "score", "Rate", "low-high")], use_cache=False)
            self.assertFalse(bad_str.ok)
            self.assertEqual(bad_str.source, "error")
            bad_blank = client.decide("x", [DecisionQuestion("b", "score", "Rate", [" ", ""])], use_cache=False)
            self.assertFalse(bad_blank.ok)
            bad_choice = client.decide("x", [DecisionQuestion("b", "choice", "Pick", ["a", "b"])], use_cache=False)
            self.assertFalse(bad_choice.ok)

            # >1,000 packed score questions must retain list[str] criteria across recursive batches & ignore bool in usage sum
            seen_criteria.clear()
            big_qs = [DecisionQuestion(f"s{i}", "score", "Rate", ["Low", "High"]) for i in range(1002)]
            big_res = client.decide("Batch test", big_qs, use_cache=False)
            self.assertTrue(big_res.ok, big_res.error)
            self.assertEqual(len(big_res.answers), 1002)
            self.assertEqual(len(seen_criteria), 1002)
            self.assertEqual(big_res.usage_metadata.get("total_input_tokens"), 240)
            self.assertNotIn("cached", big_res.usage_metadata)

            # Falsy noul=0.0, nested noul object, non-dict usageMetadata not shadowing top-level usage
            parsed, usage = parse_decision_response(
                {
                    "answers": {
                        "zero": {"type": "noul", "noul": 0.0, "confidence": 1.0},
                        "nested": {"type": "noul", "noul": {"noul": 0.81}},
                    },
                    "usageMetadata": "invalid-non-dict",
                    "usage": {"total_tokens": 99},
                },
                {"zero": "noul", "nested": "noul"},
            )
            self.assertEqual(parsed["zero"].probability, 0.0)
            self.assertAlmostEqual(parsed["nested"].probability, 0.81)
            self.assertEqual(usage, {"total_tokens": 99})


if __name__ == "__main__":
    unittest.main(verbosity=2)
