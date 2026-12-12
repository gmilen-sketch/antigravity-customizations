#!/usr/bin/env python3
"""
Role: Dual-Mode Execution, Proactive Bypass & Metadata Router (`execution_mode_router.py` v5.1 / suite v1.6.0).
Purpose: Classifies each turn into isolated SWE sandbox mode (`swe_sandbox`) vs. enterprise
  domain workspace mode (`enterprise_domain`), detects Native Proactive Swarm payloads, strips
  Turn-0 and cross-tag metadata wrappers (`<ADDITIONAL_METADATA>`, `<SYSTEM_MESSAGE>`,
  `<EPHEMERAL_MESSAGE>`, `<CONTEXT_SUMMARY>`, `<USER_SETTINGS_CHANGE>`), extracts external
  sandbox roots (`/dev/shm/<dir>`, `/tmp/<dir>`, `/var/tmp/<dir>`, `/workspace/<dir>`, `/testbed`)
  while enforcing project-workspace precedence, XDG exclusion (`~/.config`, `~/.cache`, `~/.local`),
  and scratch-prefix / file-extension guards (closing all 6 v5.1 routing defects).
How It Is Used: Imported by `src/hooks/kg_pre_invocation_hook.py`, `src/hooks/sentinel_dispatch.py`,
  and `src/hooks/agent_stop_black_hat_gate.py`, or invoked via CLI:
  `PYTHONDONTWRITEBYTECODE=1 python3 -B src/hooks/execution_mode_router.py --self-test`.
"""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

_METADATA_WRAPPER_RE = re.compile(
    r"<(ADDITIONAL_METADATA|SYSTEM_MESSAGE|EPHEMERAL_MESSAGE|CONTEXT_SUMMARY|USER_SETTINGS_CHANGE)\b[^>]*>"
    r"[\s\S]*?</\1>",
    re.IGNORECASE,
)
_UNCLOSED_TAIL_WRAPPER_RE = re.compile(
    r"<(ADDITIONAL_METADATA|SYSTEM_MESSAGE|EPHEMERAL_MESSAGE|CONTEXT_SUMMARY)\b[^>]*>[\s\S]*$",
    re.IGNORECASE,
)

SWE_SANDBOX_MARKERS = (
    "/testbed",
    "/workspace/swe-bench",
    "terminal-bench",
    "tbench",
    "swebench",
    "pytest",
    "unittest discover",
)

_EXTERNAL_SANDBOX_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(/(?:testbed|workspace|tmp|var/tmp|dev/shm)(?:/[A-Za-z0-9._-]+){1,4})"
)
_SCRATCH_BASENAME_RE = re.compile(
    r"^(?:c9_|agw_|kg_|bh_|tmp_|scratch|out\.log|audit|report|debug|test_\d+\.(?:log|txt|json|md))",
    re.IGNORECASE,
)
_NON_DIR_FILE_EXT_RE = re.compile(
    r"\.(?:md|txt|json|jsonl|log|csv|html|pdf|png|svg|py|sh|yaml|yml|toml|lock)$",
    re.IGNORECASE,
)
_XDG_PREFIXES = ("/.config/", "/.cache/", "/.local/")


_PROACTIVE_AGENT_PREFIXES = ("proactive_swarm", "proactive_prep", "forever_swarm")


def is_native_proactive_hook_payload(payload: Any) -> bool:
    """Detects Native Proactive Swarm background sessions strictly via metadata/agent ID (never free-text titles)."""
    if not isinstance(payload, dict):
        return False
    if payload.get("hideFromConversationList") is True or payload.get("isProactive") is True:
        return True
    for k in ("agentName", "agentType", "subagentType", "workflowId"):
        v = str(payload.get(k) or "").strip().lower()
        if any(v == p or v.startswith(p + "_") or v.startswith(p + "-") for p in _PROACTIVE_AGENT_PREFIXES):
            return True
    meta = payload.get("metadata")
    return isinstance(meta, dict) and meta.get("hideFromConversationList") is True


def strip_turn0_metadata(raw_text: str) -> str:
    """Strips closed and truncated metadata wrappers (`<ADDITIONAL_METADATA>`, `<SYSTEM_MESSAGE>`, etc.)."""
    if not raw_text:
        return ""
    cleaned = _METADATA_WRAPPER_RE.sub("", raw_text)
    cleaned = _UNCLOSED_TAIL_WRAPPER_RE.sub("", cleaned)
    return cleaned.strip()


def _is_xdg_path(path: str, home: str) -> bool:
    norm = os.path.expanduser(path or "").replace("\\", "/")
    home_norm = (home or os.path.expanduser("~")).rstrip("/").replace("\\", "/")
    if norm.startswith(home_norm):
        rel = norm[len(home_norm):]
        return any(rel.startswith(pref) for pref in _XDG_PREFIXES)
    return any(pref in norm for pref in _XDG_PREFIXES)


def _is_home_project_workspace(path: str, home: str) -> bool:
    if not path:
        return False
    norm = os.path.expanduser(path).replace("\\", "/")
    home_norm = (home or os.path.expanduser("~")).rstrip("/").replace("\\", "/")
    if not norm.startswith(home_norm + "/"):
        return False
    return not _is_xdg_path(norm, home_norm)


def extract_sandbox_roots(text: str, home: str = "") -> List[str]:
    """Extracts external sandbox workspace roots while filtering scratch files and extensions."""
    roots: List[str] = []
    if not text:
        return roots
    for m in _EXTERNAL_SANDBOX_PATH_RE.finditer(text):
        cand = m.group(1).rstrip("/")
        if cand in ("/tmp", "/var/tmp", "/dev/shm", "/workspace"):
            continue
        base = os.path.basename(cand)
        if _SCRATCH_BASENAME_RE.search(base) or _NON_DIR_FILE_EXT_RE.search(base):
            continue
        if cand == "/testbed" or cand.startswith("/testbed/"):
            root = "/testbed"
        else:
            parts = cand.split("/")
            # /tmp/<dir>, /dev/shm/<dir>, /workspace/<dir>, /var/tmp/<dir>
            depth = 4 if cand.startswith("/var/tmp/") or cand.startswith("/dev/shm/") else 3
            root = "/".join(parts[:depth])
        if root and root not in roots:
            roots.append(root)
    return roots


def classify_execution_mode(
    prompt_text: str = "",
    cwd: str = "",
    env: Optional[Dict[str, str]] = None,
    workspace_paths: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Classifies the turn into `swe_sandbox` vs `enterprise_domain` with v5.1 workspace precedence."""
    env_map = env if env is not None else dict(os.environ)
    home = env_map.get("HOME") or os.path.expanduser("~")
    clean_prompt = strip_turn0_metadata(prompt_text)
    combined = f"{clean_prompt}\n{cwd}".lower()

    is_swe_flag = (
        env_map.get("ANTIGRAVITY_SWE_SANDBOX") == "1"
        or env_map.get("TBENCH_SANDBOX") == "1"
        or env_map.get("AGW_EXECUTION_MODE", "").strip().upper() == "SWE_BENCHMARK_MODE"
    )
    matched_markers = [m for m in SWE_SANDBOX_MARKERS if m in combined]
    sandbox_roots = extract_sandbox_roots(clean_prompt, home=home)

    ws_list = [p for p in (workspace_paths or []) if isinstance(p, str) and p.strip()]
    if cwd and cwd not in ws_list:
        ws_list.insert(0, cwd)

    # Project workspace precedence: a real non-XDG $HOME project workspace wins over incidental /tmp mentions
    has_home_project = any(_is_home_project_workspace(p, home) for p in ws_list)
    cwd_is_sandbox = any(
        (cwd or "").startswith(pref)
        for pref in ("/testbed", "/workspace/", "/dev/shm/", "/tmp/", "/var/tmp/")
    )
    explicit_sandbox_cwd = bool(cwd_is_sandbox and not has_home_project)
    prompt_targets_sandbox = bool(
        (sandbox_roots or "terminal-bench" in combined or "/testbed" in combined)
        and not has_home_project
    )

    is_isolated_swe = bool(is_swe_flag or explicit_sandbox_cwd or prompt_targets_sandbox)
    mode = "swe_sandbox" if is_isolated_swe else "enterprise_domain"
    return {
        "mode": mode,
        "is_isolated_swe": is_isolated_swe,
        "matched_markers": matched_markers,
        "sandbox_roots": sandbox_roots,
        "has_home_project": has_home_project,
        "cleaned_prompt": clean_prompt,
        "metadata_stripped": clean_prompt != (prompt_text or "").strip(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Dual-Mode Execution Router v5.1")
    parser.add_argument("--prompt", default="", help="Raw prompt text")
    parser.add_argument("--cwd", default=os.getcwd(), help="Working directory")
    parser.add_argument("--self-test", action="store_true", help="Run hermetic self-test")
    args = parser.parse_args()

    if args.self_test:
        sample = (
            "<ADDITIONAL_METADATA>os: linux</ADDITIONAL_METADATA>\n"
            "<SYSTEM_MESSAGE>internal</SYSTEM_MESSAGE>\n"
            "Fix bug in /testbed/app.py"
        )
        res = classify_execution_mode(sample, cwd="/testbed")
        res_shm = classify_execution_mode("Run tests in /dev/shm/swe_case_1", cwd="/dev/shm/swe_case_1")
        res_home = classify_execution_mode(
            "Save report to /tmp/c9_summary.md for repo",
            cwd="/home/user/workspaces/demo",
            env={"HOME": "/home/user"},
        )
        res_pro = is_native_proactive_hook_payload({"hideFromConversationList": True})
        ok = (
            res["mode"] == "swe_sandbox"
            and res["is_isolated_swe"] is True
            and res["metadata_stripped"] is True
            and "<ADDITIONAL_METADATA>" not in res["cleaned_prompt"]
            and res_shm["is_isolated_swe"] is True
            and "/dev/shm/swe_case_1" in res_shm["sandbox_roots"]
            and res_home["mode"] == "enterprise_domain"
            and res_home["sandbox_roots"] == []
            and res_pro is True
        )
        print(json.dumps({"verdict": "PASS" if ok else "FAIL", "result": res, "shm": res_shm, "home": res_home}))
        return 0 if ok else 1

    print(json.dumps(classify_execution_mode(args.prompt, cwd=args.cwd), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
