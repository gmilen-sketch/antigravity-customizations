#!/usr/bin/env python3
"""
Role: Universal Multi-Harness Hook Adapter (v1.6.0 Clean-Room Edition).
Purpose: Bridges Antigravity CLI (`agy` 1.5.21+) / Antigravity Core 2.38+ (`SessionStart`,
  `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse` with `overwriteResult`, `Stop`)
  and non-Google harnesses such as Claude Code (`UserPromptSubmit`, `PreToolUse`, `PostToolUse`,
  `Stop`), Cursor, Windsurf, and Cloud Code to the core autonomy hooks:
  1. `lazy_plugin_bootstrap.py` (`SessionStart` one-time workspace bootstrap)
  2. `kg_pre_invocation_hook.py` (Turn-1 Pinned KV-Cache + 2-Hop KG + Adaptive Surfacing + #T5e + JIT Relay)
  3. `black_hat_in_progress_ux_hook.py` (`PostInvocation` zero-token `[!WARNING]` banner & holdback)
  4. `sentinel_dispatch.py` (`PreToolUse` Safety, `force_ask`, `GOLDFISH-RO-1`, IML-V2 + `PostToolUse` Python Sanity & JIT Sensor)
  5. `agent_stop_black_hat_gate.py` (`v4.21` Risk-Tiered Fast-Path + Adaptive Goldfish -> Judge Stop Gate)
  Automatically projects strict `hooks.proto` `protojson` fields under Antigravity Core 2.36–2.38+
  while preserving `hookSpecificOutput` and diagnostic fields under Claude Code, and fast-path
  bypasses Native Proactive Swarm payloads (`hideFromConversationList`).
How It Is Used: Invoked via `./src/hooks/run_hook_safe.sh ./src/hooks/multi_harness_hook_adapter.py --event <mode>`.
"""

import json
import os
import resource
import subprocess
import sys
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(HOOKS_DIR)
for _p in (HOOKS_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)
CHILD_RLIMIT_AS_BYTES = 24 * 1024 * 1024 * 1024  # 24 GiB virtual address space guard

TOOL_NAME_MAP = {
    "Bash": "run_command",
    "bash": "run_command",
    "Write": "write_file",
    "Edit": "edit_file",
    "MultiEdit": "edit_file",
    "Read": "read_file",
}

ANTIGRAVITY_ALLOWED_RESULT_KEYS = {
    "PreToolUse": frozenset({"decision", "reason", "overwrite", "permissionOverrides"}),
    "PostToolUse": frozenset({"overwriteResult"}),
    "PreInvocation": frozenset({"injectSteps", "terminationBehavior"}),
    "PostInvocation": frozenset({"injectSteps", "terminationBehavior"}),
    "Stop": frozenset({"decision", "reason"}),
    "SessionStart": frozenset({"injectSteps"}),
}
ANTIGRAVITY_PRE_TOOL_DECISIONS = frozenset({
    "allow",
    "deny",
    "ask",
    "force_ask",
    "deny_unless_prior_grant",
    "auto_approve",
})

_CLAUDE_ENV_VARS = (
    "CLAUDE_PROJECT_DIR",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_REMOTE",
    "CLAUDE_PLUGIN_ROOT",
    "CLAUDE_ENV_FILE",
    "CLAUDE_SESSION_ID",
    "CLAUDECODE",
)
_CLAUDE_PAYLOAD_KEYS = frozenset({
    "tool_name",
    "tool_input",
    "session_id",
    "hook_event_name",
    "stop_hook_active",
    "permission_mode",
    "user_prompt",
})
_ANTIGRAVITY_PAYLOAD_KEYS = frozenset({
    "hookEventName",
    "conversationId",
    "rootConversationId",
    "toolCall",
    "toolName",
    "toolArgs",
    "transcriptPath",
    "artifactDirectoryPath",
    "workspacePaths",
    "lastUserInput",
    "invocationNum",
    "initialNumSteps",
    "executionNum",
    "terminationReason",
    "fullyIdle",
    "continuationActive",
    "hideFromConversationList",
})


_PROACTIVE_AGENT_PREFIXES = ("proactive_swarm", "proactive_prep", "forever_swarm")
_READONLY_TOOLS = frozenset({
    "read_file", "view_file", "Read", "list_dir", "find_by_name",
    "grep_search", "search_web", "view_file_outline", "view_code_item",
})


def is_native_proactive_payload(raw_payload: Optional[Dict[str, Any]]) -> bool:
    """Returns True strictly for background Native Proactive Swarm sessions (never matches free-text titles)."""
    if not isinstance(raw_payload, dict):
        return False
    if raw_payload.get("hideFromConversationList") is True or raw_payload.get("isProactive") is True:
        return True
    for k in ("agentName", "agentType", "subagentType", "workflowId"):
        v = str(raw_payload.get(k) or "").strip().lower()
        if any(v == p or v.startswith(p + "_") or v.startswith(p + "-") for p in _PROACTIVE_AGENT_PREFIXES):
            return True
    meta = raw_payload.get("metadata")
    if isinstance(meta, dict) and meta.get("hideFromConversationList") is True:
        return True
    return False


def detect_target_harness(
    raw_payload: Optional[Dict[str, Any]] = None,
    mode: str = "",
    env: Optional[Dict[str, str]] = None,
) -> str:
    """Detects whether the caller is Antigravity Core (strict protojson) or Claude Code."""
    env_map = env if env is not None else os.environ
    explicit = str(env_map.get("AGY_HOOK_HARNESS") or env_map.get("MULTI_HARNESS_TARGET") or "").strip().lower()
    if explicit in ("claude", "claude-code", "claude_code"):
        return "claude"
    if explicit in ("antigravity", "agy"):
        return "antigravity"
    if mode == "UserPromptSubmit":
        return "claude"
    if any(env_map.get(k) for k in _CLAUDE_ENV_VARS):
        return "claude"
    if isinstance(raw_payload, dict):
        has_agy = any(k in raw_payload for k in _ANTIGRAVITY_PAYLOAD_KEYS)
        has_claude = any(k in raw_payload for k in _CLAUDE_PAYLOAD_KEYS)
        if has_claude and not has_agy:
            return "claude"
    return "antigravity"


def project_antigravity_hook_result(event_name: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Projects a hook result strictly to valid `hooks.proto` protojson keys for Antigravity Core 2.36–2.38+."""
    allowed = ANTIGRAVITY_ALLOWED_RESULT_KEYS.get(event_name, frozenset())
    if not allowed or not isinstance(result, dict):
        return {}
    projected: Dict[str, Any] = {}
    for k, v in result.items():
        if k not in allowed or v is None:
            continue
        if k == "injectSteps" and (not isinstance(v, list) or not v):
            continue
        if k in ("reason", "terminationBehavior", "overwriteResult") and v == "":
            continue
        projected[k] = v
    return projected


def apply_child_rlimit_as(max_bytes: int = CHILD_RLIMIT_AS_BYTES) -> bool:
    """Applies a 24 GiB RLIMIT_AS virtual memory ceiling to prevent runaway child OOMs."""
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        new_soft = max_bytes if (soft == resource.RLIM_INFINITY or soft > max_bytes) else soft
        new_hard = max_bytes if (hard == resource.RLIM_INFINITY or hard > max_bytes) else hard
        if new_soft > new_hard:
            new_soft = new_hard
        resource.setrlimit(resource.RLIMIT_AS, (new_soft, new_hard))
        return True
    except Exception:
        return False


def adapt_pre_tool_use(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Translates Antigravity / Claude Code / generic PreToolUse payload to Sentinel Dispatcher and back."""
    if is_native_proactive_payload(raw_payload):
        return {"decision": "allow"}
    event_name = str(raw_payload.get("hookEventName") or raw_payload.get("event") or "PreToolUse")
    if event_name == "PostToolUse":
        return adapt_post_tool_use(raw_payload, harness=harness)

    tool_call = raw_payload.get("toolCall") if isinstance(raw_payload.get("toolCall"), dict) else {}
    tool_name = raw_payload.get("toolName") or tool_call.get("name") or raw_payload.get("tool_name") or ""
    tool_args = raw_payload.get("toolArgs") or tool_call.get("args") or raw_payload.get("tool_input") or {}
    mapped_tool = TOOL_NAME_MAP.get(tool_name, tool_name)
    norm_args = dict(tool_args) if isinstance(tool_args, dict) else {}
    if "command" in norm_args and "CommandLine" not in norm_args:
        norm_args["CommandLine"] = norm_args["command"]
    if "file_path" in norm_args and "TargetFile" not in norm_args:
        norm_args["TargetFile"] = norm_args["file_path"]
        if "Path" not in norm_args:
            norm_args["Path"] = norm_args["file_path"]

    agy_payload: Dict[str, Any] = {
        "hookEventName": event_name,
        "toolName": mapped_tool,
        "toolArgs": norm_args,
        "rootConversationId": (
            raw_payload.get("rootConversationId")
            or raw_payload.get("conversationId")
            or raw_payload.get("session_id")
            or "multi-harness-session"
        ),
    }
    for passthrough_key in ("conversationId", "agentName", "agentType", "subagentType", "role", "transcriptPath", "cwd", "userPrompt", "lastUserInput"):
        if passthrough_key in raw_payload:
            agy_payload[passthrough_key] = raw_payload[passthrough_key]

    try:
        sub_timeout = max(1, int(os.environ.get("AGY_HOOK_SUBPROCESS_TIMEOUT", "15")))
    except ValueError:
        sub_timeout = 15

    proc = None
    exec_err = ""
    try:
        proc = subprocess.run(
            [sys.executable, "-B", os.path.join(HOOKS_DIR, "sentinel_dispatch.py")],
            input=json.dumps(agy_payload),
            text=True,
            capture_output=True,
            timeout=sub_timeout,
            preexec_fn=lambda: apply_child_rlimit_as(CHILD_RLIMIT_AS_BYTES),
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        exec_err = f"{type(exc).__name__}: {exc}"

    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        if mapped_tool in _READONLY_TOOLS:
            res: Dict[str, Any] = {"decision": "allow"}
        else:
            if exec_err:
                err_tail = exec_err
            elif proc is not None and (proc.stderr or "").strip():
                err_tail = (proc.stderr or "").strip().splitlines()[-1]
            else:
                err_tail = f"exit={proc.returncode if proc is not None else 'error'}"
            res = {
                "decision": "force_ask",
                "reason": f"Sentinel PreToolUse crash fallback (fail-closed for `{mapped_tool or 'unknown'}`): {err_tail[:180]}",
            }
    else:
        try:
            parsed_res = json.loads(proc.stdout.strip())
            res = parsed_res if isinstance(parsed_res, dict) else {"decision": "force_ask", "reason": "Non-dict sentinel output"}
        except ValueError:
            res = (
                {"decision": "allow"}
                if mapped_tool in _READONLY_TOOLS
                else {"decision": "force_ask", "reason": "Malformed sentinel JSON output (fail-closed)"}
            )

    decision = res.get("decision", "allow")
    reason = res.get("reason") or res.get("message") or ""
    target = harness or detect_target_harness(raw_payload, mode="PreToolUse")

    if target == "claude":
        claude_perm = "allow" if decision == "allow" else ("ask" if decision in ("ask", "force_ask") else "deny")
        out: Dict[str, Any] = {
            "decision": decision,
            "rootConversationId": agy_payload["rootConversationId"],
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": claude_perm,
            },
        }
        if isinstance(res.get("overwrite"), dict):
            out["overwrite"] = res["overwrite"]
        if reason:
            out["reason"] = reason
            out["hookSpecificOutput"]["permissionDecisionReason"] = reason
        return out

    agy_decision = "deny" if decision == "block" else decision
    if agy_decision not in ANTIGRAVITY_PRE_TOOL_DECISIONS:
        agy_decision = "deny"
    agy_out: Dict[str, Any] = {"decision": agy_decision}
    if isinstance(res.get("overwrite"), dict):
        agy_out["overwrite"] = res["overwrite"]
    if isinstance(res.get("permissionOverrides"), list):
        agy_out["permissionOverrides"] = res["permissionOverrides"]
    if reason:
        agy_out["reason"] = reason
    return project_antigravity_hook_result("PreToolUse", agy_out)


def adapt_post_tool_use(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Routes PostToolUse payloads (Antigravity & Claude Code) through Post-Edit Sanity Guard & JIT sensor."""
    if is_native_proactive_payload(raw_payload):
        return {}
    target = harness or detect_target_harness(raw_payload, mode="PostToolUse")

    norm_payload = dict(raw_payload) if isinstance(raw_payload, dict) else {}
    tool_call = norm_payload.get("toolCall") if isinstance(norm_payload.get("toolCall"), dict) else {}
    raw_tname = str(norm_payload.get("toolName") or tool_call.get("name") or norm_payload.get("tool_name") or "").strip()
    mapped_tool = TOOL_NAME_MAP.get(raw_tname, raw_tname)
    raw_targs = norm_payload.get("toolArgs") or tool_call.get("args") or norm_payload.get("tool_input") or {}
    norm_args = dict(raw_targs) if isinstance(raw_targs, dict) else {}
    if "file_path" in norm_args and "Path" not in norm_args:
        norm_args["Path"] = norm_args["file_path"]
    if "command" in norm_args and "CommandLine" not in norm_args:
        norm_args["CommandLine"] = norm_args["command"]
    if norm_payload.get("result") is None and norm_payload.get("toolResult") is None:
        if norm_payload.get("tool_response") is not None:
            norm_payload["result"] = norm_payload["tool_response"]
        elif norm_payload.get("toolOutput") is not None:
            norm_payload["result"] = norm_payload["toolOutput"]
    if mapped_tool:
        norm_payload["toolName"] = mapped_tool
        norm_payload["toolArgs"] = norm_args
        norm_payload["toolCall"] = {"name": mapped_tool, "args": norm_args}

    res: Dict[str, Any] = {}
    try:
        from sentinel_dispatch import evaluate_post_tool_call
        evaluated = evaluate_post_tool_call(norm_payload)
        if isinstance(evaluated, dict):
            res = evaluated
    except (ImportError, OSError, ValueError):
        res = {}

    if target == "claude":
        if res.get("overwriteResult"):
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": str(res["overwriteResult"]),
                }
            }
        return {}
    return project_antigravity_hook_result("PostToolUse", res)


def adapt_session_start(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Runs lazy_plugin_bootstrap on SessionStart and projects strict SessionStartHookResult."""
    if is_native_proactive_payload(raw_payload):
        return {}
    try:
        subprocess.run(
            [sys.executable, "-B", os.path.join(HOOKS_DIR, "lazy_plugin_bootstrap.py")],
            input=json.dumps(raw_payload),
            text=True,
            capture_output=True,
            timeout=12,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    return {}


def adapt_pre_invocation(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Translates Antigravity PreInvocation or Claude Code UserPromptSubmit to KG grounding."""
    if is_native_proactive_payload(raw_payload):
        return {}
    from kg_pre_invocation_hook import run_pre_invocation_grounding, extract_root_conversation_id

    root_cid = extract_root_conversation_id(raw_payload)
    prompt_text = str(
        raw_payload.get("prompt")
        or raw_payload.get("user_prompt")
        or raw_payload.get("lastUserInput")
        or raw_payload.get("query")
        or ""
    )
    ws_paths = raw_payload.get("workspacePaths")
    fallback_cwd = ws_paths[0] if isinstance(ws_paths, list) and ws_paths and isinstance(ws_paths[0], str) else ""
    raw_inv = raw_payload.get("invocationNum", raw_payload.get("invocation_num", 1))
    try:
        inv_num = max(1, int(raw_inv))
    except (TypeError, ValueError):
        inv_num = 1
    grounding = run_pre_invocation_grounding(
        prompt_text=prompt_text,
        session_id=str(raw_payload.get("session_id") or root_cid),
        root_conversation_id=root_cid,
        cwd=str(raw_payload.get("cwd") or raw_payload.get("workspacePath") or fallback_cwd),
        transcript_path=str(raw_payload.get("transcriptPath") or ""),
        model_name=str(raw_payload.get("modelName") or raw_payload.get("model") or ""),
        invocation_num=inv_num,
    )
    ephemeral = grounding.get("ephemeral_message", "")
    target = harness or detect_target_harness(raw_payload, mode="PreInvocation")

    if target == "claude":
        out: Dict[str, Any] = {
            "decision": "allow",
            "rootConversationId": root_cid,
            "matched_skills": grounding.get("matched_skills", []),
            "pinned_entities_count": len(grounding.get("pinned_entities", [])),
        }
        if ephemeral:
            out["injectSteps"] = [{"systemMessage": {"systemMessage": ephemeral}}]
            out["hookSpecificOutput"] = {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": ephemeral,
            }
        return out

    agy_out: Dict[str, Any] = {}
    if ephemeral:
        agy_out["injectSteps"] = [{"systemMessage": {"systemMessage": ephemeral}}]
    return project_antigravity_hook_result("PreInvocation", agy_out)


def adapt_post_invocation(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Translates Antigravity PostInvocation payload to zero-token Black-Hat UI status banner."""
    if is_native_proactive_payload(raw_payload):
        return {}
    from black_hat_in_progress_ux_hook import evaluate_post_invocation

    res = evaluate_post_invocation(raw_payload)
    out = dict(res) if isinstance(res, dict) else {}
    target = harness or detect_target_harness(raw_payload, mode="PostInvocation")
    if target == "claude":
        out.setdefault("decision", "allow")
        return out
    return project_antigravity_hook_result("PostInvocation", out)


def adapt_stop(raw_payload: Dict[str, Any], harness: Optional[str] = None) -> Dict[str, Any]:
    """Translates Antigravity or Claude Code Stop hook payload to Black-Hat Gate v4.21."""
    if is_native_proactive_payload(raw_payload):
        return {"decision": "allow"}
    from agent_stop_black_hat_gate import evaluate

    target = harness or detect_target_harness(raw_payload, mode="Stop")
    if raw_payload.get("stop_hook_active") is True:
        if target == "claude":
            return {"decision": "allow", "audit": "stop_hook_active guard prevented infinite loop"}
        return {"decision": "allow"}

    res = evaluate(raw_payload)
    decision = res.get("decision", "allow")
    if target == "claude":
        out: Dict[str, Any] = {
            "decision": decision,
            "audit": res.get("audit", ""),
            "rootConversationId": res.get("rootConversationId", ""),
        }
        if decision == "continue" and res.get("reason"):
            out["reason"] = res["reason"]
        return out

    agy_out: Dict[str, Any] = {"decision": decision}
    if decision == "continue" and res.get("reason"):
        agy_out["reason"] = res["reason"]
    return project_antigravity_hook_result("Stop", agy_out)


def _resolve_event_mode(argv: List[str]) -> str:
    """Resolves the hook event mode from `--event <mode>`, `--event=<mode>`, or positional `argv[1]`."""
    if len(argv) <= 1:
        return "pre-tool-use"
    for idx in range(1, len(argv)):
        arg = argv[idx]
        if arg == "--event" and idx + 1 < len(argv):
            return argv[idx + 1]
        if arg.startswith("--event="):
            return arg.split("=", 1)[1]
    return argv[1]


def main() -> None:
    mode = _resolve_event_mode(sys.argv)
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}

    harness = detect_target_harness(payload, mode=mode)
    if mode in ("pre-tool-use", "PreToolUse"):
        out = adapt_pre_tool_use(payload, harness=harness)
    elif mode in ("post-tool-use", "PostToolUse"):
        out = adapt_post_tool_use(payload, harness=harness)
    elif mode in ("session-start", "SessionStart"):
        out = adapt_session_start(payload, harness=harness)
    elif mode in ("pre-invocation", "PreInvocation", "UserPromptSubmit"):
        out = adapt_pre_invocation(payload, harness=harness)
    elif mode in ("post-invocation", "PostInvocation"):
        out = adapt_post_invocation(payload, harness=harness)
    elif mode in ("stop", "Stop"):
        out = adapt_stop(payload, harness=harness)
    else:
        out = {"decision": "allow"} if harness == "claude" else {}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
