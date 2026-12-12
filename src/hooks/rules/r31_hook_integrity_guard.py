#!/usr/bin/env python3
"""Rule 31 Control-Plane Self-Protection & IML-V2 Memory Governance Gate (v1.6.0).

Role:
  PreToolUse Control-Plane Integrity & Memory Governance Guard (`src/hooks/rules/r31_hook_integrity_guard.py`).

Purpose:
  1. Escalates autonomous agent mutations targeting `hooks.json`, `mcp_config.json`,
     `mcp.json`, or active hook/security enforcement scripts (including v1.6.0 modules)
     via `decision = "force_ask"` (enforced even in Turbo mode) unless
     `ANTIGRAVITY_ALLOW_HOOK_ADMIN=1`, including `python3 -B -c` and heredoc shell mutations.
  2. Enforces Unified Memory Governance Kernels (`IML-V2-01` & `IML-V2-02`):
     - `evaluate_memory_write_bounds_and_blind_edit_guard`: simulates post-edit byte size
       across `write_file`, `edit_file`, and `multi_replace_file_content` to enforce the
       2 MiB hard write cap (`EFBIG`), and blocks blind edits on truncated memory reads.
     - `enforce_actor_class_memory_write_authority`: blocks read-only verification
       subagents (`black-hat-goldfish`, `black-hat-judge`, `black-hat-critic`) and
       evaluators (checked across `agentName`, `subagentType`, `agentType`, and `role`)
       from mutating persistent `memory/` files.

How It Is Used:
  - Imported by `src/hooks/sentinel_dispatch.py` on write/exec `PreToolUse` events.
"""

import os
import re
from typing import Any, Dict, List, Optional, Set

PROTECTED_BASENAMES = {
    "hooks.json",
    "mcp_config.json",
    "mcp.json",
    "sentinel_dispatch.py",
    "agent_stop_black_hat_gate.py",
    "black_hat_in_progress_ux_hook.py",
    "multi_harness_hook_adapter.py",
    "kg_pre_invocation_hook.py",
    "run_hook_safe.sh",
    "r31_hook_integrity_guard.py",
    "destructive_commands.py",
    "deprecated_models.py",
    "rule_11_anonymization.py",
    "post_edit_sanity_guard.py",
    "context_handoff_and_jit.py",
    "execution_mode_router.py",
    "v421_calibration.py",
    "black_hat_analyzer.py",
    "public_decision_client.py",
    "posttool_output_reducer.py",
}

_WRITE_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "Write",
    "Edit",
    "MultiEdit",
})

MEMORY_HARD_BYTE_CAP = 2 * 1024 * 1024  # 2 MiB EFBIG hard ceiling
READONLY_ACTOR_CLASSES = frozenset({
    "black-hat-goldfish",
    "black_hat_goldfish",
    "black-hat-judge",
    "black_hat_judge",
    "black-hat-critic",
    "black_hat_critic",
    "evaluator",
})


def is_memory_target_path(target_path: str) -> bool:
    """Returns True if target_path points inside a persistent `memory/` directory."""
    norm = os.path.expanduser(str(target_path or "")).replace("\\", "/")
    return "/memory/" in norm or norm.startswith("memory/")


def enforce_actor_class_memory_write_authority(
    tool_name: str,
    target_path: str,
    actor_class: str = "root",
) -> Optional[Dict[str, str]]:
    """IML-V2-02: Blocks read-only verification subagents and evaluators from mutating memory files."""
    if tool_name not in _WRITE_TOOLS or not is_memory_target_path(target_path):
        return None
    actor = str(actor_class or "root").strip().lower()
    if actor in READONLY_ACTOR_CLASSES or any(ro in actor for ro in ("black-hat-goldfish", "black-hat-judge", "black-hat-critic")):
        return {
            "decision": "deny",
            "reason": (
                f"IML-V2-02 Memory Governance: Actor class '{actor}' has read-only memory authority "
                f"and cannot mutate '{os.path.basename(target_path)}'."
            ),
        }
    return None


def _estimate_post_edit_byte_size(tool_name: str, tool_args: Dict[str, Any], target_path: str) -> int:
    expanded = os.path.expanduser(target_path) if target_path else ""
    existing_text = ""
    if expanded and os.path.isfile(expanded):
        try:
            with open(expanded, "r", encoding="utf-8", errors="ignore") as fh:
                existing_text = fh.read()
        except OSError:
            existing_text = ""

    if tool_name in ("write_file", "write_to_file", "Write"):
        content = str(tool_args.get("Content") or tool_args.get("content") or tool_args.get("CodeContent") or "")
        total = len(content.encode("utf-8"))
        if tool_args.get("Append") is True:
            total += len(existing_text.encode("utf-8"))
        return total

    simulated = existing_text
    chunks = tool_args.get("ReplacementChunks") or tool_args.get("Edits") or tool_args.get("edits")
    if isinstance(chunks, list) and chunks:
        for ch in chunks:
            if not isinstance(ch, dict):
                continue
            old_s = str(ch.get("TargetContent") or ch.get("Target") or ch.get("old_string") or "")
            new_s = str(ch.get("ReplacementContent") or ch.get("Replacement") or ch.get("new_string") or "")
            if old_s and old_s in simulated:
                simulated = simulated.replace(old_s, new_s)
            else:
                simulated += new_s
        return len(simulated.encode("utf-8"))

    old_s = str(tool_args.get("Target") or tool_args.get("TargetContent") or tool_args.get("old_string") or "")
    new_s = str(tool_args.get("Replacement") or tool_args.get("ReplacementContent") or tool_args.get("new_string") or "")
    if old_s and old_s in simulated:
        simulated = simulated.replace(old_s, new_s)
    else:
        simulated += new_s
    return len(simulated.encode("utf-8"))


def evaluate_memory_write_bounds_and_blind_edit_guard(
    tool_name: str,
    tool_args: Dict[str, Any],
    truncated_memory_paths: Optional[Set[str]] = None,
) -> Optional[Dict[str, str]]:
    """IML-V2-01: Enforces 2 MiB hard byte cap across all write/edit tools and blocks blind edits."""
    if tool_name not in _WRITE_TOOLS:
        return None
    target = str(
        tool_args.get("Path")
        or tool_args.get("TargetFile")
        or tool_args.get("file_path")
        or ""
    ).strip().strip()
    if not is_memory_target_path(target):
        return None

    byte_len = _estimate_post_edit_byte_size(tool_name, tool_args, target)
    if byte_len > MEMORY_HARD_BYTE_CAP:
        return {
            "decision": "deny",
            "reason": (
                f"IML-V2-01 Memory Byte Cap: Post-edit size of '{os.path.basename(target)}' ({byte_len} bytes) "
                f"exceeds the 2 MiB ({MEMORY_HARD_BYTE_CAP} B) hard limit; split across focused topic files."
            ),
        }

    norm_target = os.path.realpath(os.path.expanduser(target)) if target else ""
    trunc_set = {os.path.realpath(os.path.expanduser(p)) for p in (truncated_memory_paths or set()) if p}
    if tool_name in ("edit_file", "replace_file_content", "multi_replace_file_content", "Edit", "MultiEdit") and norm_target in trunc_set:
        return {
            "decision": "deny",
            "reason": (
                f"IML-V2-01 Blind-Edit Guard: '{os.path.basename(target)}' was previously read in truncated form. "
                "Read the target line range cleanly before editing."
            ),
        }
    return None


def verify_comment_author_trust_and_shell_boundary(
    comment_author: str,
    authenticated_user: str,
    allowed_maintainers: List[str],
    shell_command: str,
) -> Dict[str, Any]:
    """AGW-W12-05: Verifies comment-author trust and inspects shell/python/heredoc chains for control-plane bypasses."""
    author_norm = (comment_author or "").strip().lower()
    user_norm = (authenticated_user or "").strip().lower()
    maintainers = {m.strip().lower() for m in (allowed_maintainers or []) if m}
    author_trusted = bool(author_norm and (author_norm == user_norm or author_norm in maintainers))

    cmd = shell_command or ""
    subshell_bypass = bool(
        re.search(
            r"\b(?:eval|python(?:\d+(?:\.\d+)?)?(?:\s+-[A-Za-z0-9]+)*\s+(?:-c|-(?=\s|$)|<<)|(?:sh|bash|zsh|dash)\s+-c)\b|<<-?\s*['\"]?[A-Za-z_]",
            cmd,
        )
        and any(b in cmd for b in PROTECTED_BASENAMES)
    )
    direct_mutation = any(
        re.search(
            r"(>|>>|\brm\b|\bmv\b|\bsed\b[^\n;|&]*(?:\s-[a-zA-Z]*i|\s--in-place\b)|\btee\b|\bcp\b|\bchmod\b|\bperl\b[^\n;|&]*\s-[a-zA-Z]*i).*"
            + re.escape(b),
            cmd,
            re.DOTALL,
        )
        for b in PROTECTED_BASENAMES
    )
    shell_safe = not (subshell_bypass or direct_mutation)
    return {
        "passed": author_trusted and shell_safe,
        "author_trusted": author_trusted,
        "shell_safe": shell_safe,
        "subshell_bypass_detected": subshell_bypass,
    }


def check_case_q_manual_release_lock(target_path: str, is_release_sync: bool = False) -> Dict[str, Any]:
    """Case Q Manual Release Lock: Blocks background daemon/dreaming writes to live user plugin/rule directories."""
    norm = (target_path or "").replace("\\", "/")
    is_live_system_target = any(
        seg in norm
        for seg in ("/.gemini/config/plugins/", "/.gemini/config/rules/", "/.claude/settings.json")
    )
    allowed = (not is_live_system_target) or bool(is_release_sync) or os.environ.get("ANTIGRAVITY_ALLOW_HOOK_ADMIN") == "1"
    return {
        "allowed": allowed,
        "is_live_system_target": is_live_system_target,
        "decision": "allow" if allowed else "deny",
    }


def check(
    tool_name: str,
    tool_args: Dict[str, Any],
    ctx: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, str]]:
    ctx_map = ctx if isinstance(ctx, dict) else {}
    target = str(
        tool_args.get("Path")
        or tool_args.get("TargetFile")
        or tool_args.get("file_path")
        or ""
    ).strip()

    if tool_name in _WRITE_TOOLS and target:
        for actor_key in ("agentName", "subagentType", "agentType", "role"):
            actor = str(ctx_map.get(actor_key) or "").strip()
            if actor:
                actor_denial = enforce_actor_class_memory_write_authority(tool_name, target, actor_class=actor)
                if actor_denial:
                    return actor_denial
        mem_denial = evaluate_memory_write_bounds_and_blind_edit_guard(
            tool_name,
            tool_args,
            truncated_memory_paths=ctx_map.get("truncated_memory_paths"),
        )
        if mem_denial:
            return mem_denial

    if os.environ.get("ANTIGRAVITY_ALLOW_HOOK_ADMIN") == "1":
        return None
    if tool_name in _WRITE_TOOLS:
        base = os.path.basename(target)
        if base in PROTECTED_BASENAMES:
            return {
                "decision": "force_ask",
                "reason": (
                    f"Control-Plane Integrity Guard: Modifying protected control-plane file "
                    f"'{base}' requires explicit human confirmation."
                ),
            }
    elif tool_name == "run_command":
        cmd = str(tool_args.get("CommandLine") or tool_args.get("command") or "")
        boundary = verify_comment_author_trust_and_shell_boundary(
            comment_author="local_operator",
            authenticated_user="local_operator",
            allowed_maintainers=["local_operator"],
            shell_command=cmd,
        )
        if not boundary["shell_safe"]:
            return {
                "decision": "force_ask",
                "reason": (
                    "Control-Plane Integrity Guard: Shell or subshell mutation targeting protected "
                    "control-plane files requires explicit human confirmation."
                ),
            }
    return None


check_r31_integrity = check
