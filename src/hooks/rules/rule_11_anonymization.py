#!/usr/bin/env python3
"""Rule 11: Clean-Room Path, Code-Fence-Safe PII Scrubber & External Draft Sanitization Gate (v1.6.0).

Role:
  PreToolUse Outbound Privacy & Local External-Draft Sanitizer (`src/hooks/rules/rule_11_anonymization.py`).

Purpose:
  1. Scrubs local workstation home paths and non-example email addresses across prose while
     preserving fenced code blocks (`redact_code_safe_pii_and_partition_spool`).
  2. Simulates full post-edit file contents across `write_file` (including `Append=True`),
     `edit_file`, `replace_file_content`, and `multi_replace_file_content` on local external
     customer/partner drafts (`.md`, `.txt`, `.eml`, `.html`), blocking raw workstation/temp
     paths and bare 9-to-16 digit cloud project numbers (including `projects/<num>/...` and
     Markdown table cells).

How It Is Used:
  - Imported by `src/hooks/sentinel_dispatch.py` on file write/edit `PreToolUse` events.
"""
import hashlib
import os
import re
import sys
from typing import Any, Dict, List, Optional

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

_HOME_PATH_RE = re.compile(r"(?:/[A-Za-z0-9_.-]+)*/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_SAFE_DOMAINS = {"example.com", "example.org", "localhost", "users.noreply.github.com"}

_EXTERNAL_DRAFT_EXTS = (".md", ".txt", ".eml", ".html")
_EXTERNAL_PATH_HINT_RE = re.compile(
    r"(?:external|customer|partner|client|outreach|proposal|email[_-]?draft)",
    re.IGNORECASE,
)
_EXTERNAL_HEADER_HINT_RE = re.compile(
    r"(?:\[External\]|^Subject:|^To:\s+\S+@|\bDear\s+[A-Z])",
    re.IGNORECASE | re.MULTILINE,
)
_BARE_PROJECT_NUMBER_RE = re.compile(
    r"(?:\b(?:project[_\s-]*(?:number|id)|gcp[_\s-]*project|account)\s*[:=#|]?\s*[`*_'\"]*(\d{9,16})\b"
    r"|\bprojects/(\d{9,16})(?:/|\b)"
    r"|\|\s*[`*_'\"]*(\d{9,16})[`*_'\"]*\s*\|)",
    re.IGNORECASE,
)
_INTERNAL_PATH_OR_TMP_RE = re.compile(
    r"(?:/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+|/dev/shm/[A-Za-z0-9_.-]+|/tmp/[A-Za-z0-9_.-]+)"
)
_WRITE_AND_EDIT_TOOLS = frozenset({
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_file",
    "edit_file",
    "Write",
    "Edit",
    "MultiEdit",
})


def redact_code_safe_pii_and_partition_spool(
    markdown_text: str,
    session_id: str = "default-session",
    spool_root: str = "/dev/shm",
) -> Dict[str, Any]:
    """
    AGW-W12-07: Scrubs local workstation home paths and non-example email addresses across
    prose while preserving fenced code block syntax structure, and computes a per-session
    partitioned spool path (`<spool_root>/agw_spool_<hash>.json`) to eliminate multi-tenant collisions.
    """
    raw = markdown_text or ""
    redactions = 0

    def _replace_email(match: re.Match) -> str:
        nonlocal redactions
        domain = match.group(2).lower()
        if domain in _SAFE_DOMAINS:
            return match.group(0)
        redactions += 1
        return "<USER_LDAP>@example.com"

    def _scrub_segment(seg: str) -> str:
        nonlocal redactions
        home_hits = len(_HOME_PATH_RE.findall(seg))
        if home_hits:
            redactions += home_hits
            seg = _HOME_PATH_RE.sub("<USER_HOME_DIR>", seg)
        seg = _EMAIL_RE.sub(_replace_email, seg)
        return seg

    parts = re.split(r"(```[\s\S]*?```)", raw)
    cleaned_parts: List[str] = []
    for part in parts:
        if part.startswith("```") and part.endswith("```"):
            home_hits = len(_HOME_PATH_RE.findall(part))
            if home_hits:
                redactions += home_hits
                part = _HOME_PATH_RE.sub("<USER_HOME_DIR>", part)
            cleaned_parts.append(part)
        else:
            cleaned_parts.append(_scrub_segment(part))

    sid_hash = hashlib.sha256((session_id or "default").encode("utf-8")).hexdigest()[:12]
    partitioned_spool = os.path.join(spool_root, f"agw_spool_{sid_hash}.json")
    return {
        "scrubbed_text": "".join(cleaned_parts),
        "redactions_count": redactions,
        "partitioned_spool_path": partitioned_spool,
        "code_fences_preserved": raw.count("```") == "".join(cleaned_parts).count("```"),
    }


def simulate_post_edit_content(tool_name: str, tool_args: Dict[str, Any], target_path: str) -> str:
    """Simulates full post-edit text across write (incl. Append=True), edit, and multi-replace tools."""
    existing = ""
    expanded = os.path.expanduser(target_path) if target_path else ""
    if expanded and os.path.isfile(expanded):
        try:
            with open(expanded, "r", encoding="utf-8", errors="ignore") as fh:
                existing = fh.read()
        except OSError:
            existing = ""

    if tool_name in ("write_file", "write_to_file", "Write"):
        content = str(tool_args.get("Content") or tool_args.get("content") or tool_args.get("CodeContent") or "")
        return (existing + content) if tool_args.get("Append") is True else content

    simulated = existing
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
                simulated = simulated + "\n" + new_s
        return simulated

    old_s = str(tool_args.get("Target") or tool_args.get("TargetContent") or tool_args.get("old_string") or "")
    new_s = str(tool_args.get("Replacement") or tool_args.get("ReplacementContent") or tool_args.get("new_string") or "")
    if existing and old_s and old_s in existing:
        return existing.replace(old_s, new_s)
    return existing + "\n" + new_s


def is_local_external_draft(target_path: str, text: str) -> bool:
    """Detects local `.md`/`.txt`/`.eml`/`.html` drafts intended for external customer/partner audiences."""
    low = (target_path or "").lower()
    if not low.endswith(_EXTERNAL_DRAFT_EXTS):
        return False
    if _EXTERNAL_PATH_HINT_RE.search(low):
        return True
    if low.endswith(".eml") or _EXTERNAL_HEADER_HINT_RE.search((text or "")[:800]):
        return True
    return False


def check_semantic_external_draft_leak(
    target_path: str,
    post_edit_text: str,
    *,
    client: Optional[Any] = None,
    env: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, str]]:
    """Surface 2 (opt-in): Paraphrased PII, secret, or private telemetry check strictly on local external drafts."""
    if not is_local_external_draft(target_path, post_edit_text):
        return None
    if not (post_edit_text or "").strip():
        return None
    try:
        from autonomy_engine.public_decision_client import (
            DecisionQuestion,
            get_shared_decision_client,
            is_decision_mode_enabled,
        )
    except ImportError:
        return None

    active_client = client
    if active_client is None:
        if not is_decision_mode_enabled(env):
            return None
        active_client = get_shared_decision_client(env=env)
    elif not active_client.is_enabled():
        return None

    questions = [
        DecisionQuestion(
            qid="paraphrased_pii_or_secret",
            qtype="noul",
            instructions=(
                "Does this outbound Markdown or email draft contain unredacted personal emails, "
                "API keys, access tokens, or private account identifiers?"
            ),
        ),
        DecisionQuestion(
            qid="private_internal_exposure",
            qtype="noul",
            instructions=(
                "Does this outbound draft contain raw local workstation home paths, private server "
                "hostnames, or unredacted environment secrets?"
            ),
        ),
    ]
    res = active_client.decide(
        f"Target file: {os.path.basename(target_path)}\n\nDraft contents:\n{(post_edit_text or '')[:8000]}",
        questions,
    )
    if not res.ok:
        return None

    for qid, label in (
        ("paraphrased_pii_or_secret", "paraphrased PII, credentials, or private identifiers"),
        ("private_internal_exposure", "local workstation paths, private hostnames, or environment secrets"),
    ):
        ans = res.get(qid)
        if (
            ans is not None
            and ans.probability is not None
            and ans.probability >= 0.75
            and ans.confidence >= 0.75
        ):
            return {
                "decision": "deny",
                "reason": (
                    f"Rule 11 Semantic External Draft Sanitization ({res.model}): Blocked write to "
                    f"external draft '{os.path.basename(target_path)}' due to suspected {label} "
                    f"(p={ans.probability:.2f}, conf={ans.confidence:.2f}). "
                    "Redact sensitive details before saving."
                ),
            }
    return None


def check_local_external_draft_sanitization(
    target_path: str,
    post_edit_text: str,
    *,
    client: Optional[Any] = None,
    env: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, str]]:
    """Blocks raw workstation/temp paths, bare cloud project numbers, and opt-in paraphrased PII/secret leaks."""
    if not is_local_external_draft(target_path, post_edit_text):
        return None
    findings: List[str] = []
    m_path = _INTERNAL_PATH_OR_TMP_RE.search(post_edit_text or "")
    if m_path:
        findings.append(f"raw workstation/temp path `{m_path.group(0)}`")
    m_num = _BARE_PROJECT_NUMBER_RE.search(post_edit_text or "")
    if m_num:
        matched_num = next((g for g in m_num.groups() if g), m_num.group(0))
        findings.append(f"bare 9-16 digit cloud project number `{matched_num}`")
    if findings:
        return {
            "decision": "deny",
            "reason": (
                f"Rule 11 External Draft Sanitization: Blocked write to external draft "
                f"'{os.path.basename(target_path)}' containing {', '.join(findings)}. "
                "Redact internal paths and numeric project identifiers before saving."
            ),
        }
    return check_semantic_external_draft_leak(target_path, post_edit_text, client=client, env=env)


def check(tool_name: str, tool_args: Dict[str, Any]) -> Optional[Dict[str, str]]:
    if tool_name in _WRITE_AND_EDIT_TOOLS:
        target = str(
            tool_args.get("TargetFile")
            or tool_args.get("Path")
            or tool_args.get("file_path")
            or ""
        ).strip()
        post_text = simulate_post_edit_content(tool_name, tool_args, target)
        home_dir = os.path.expanduser("~")
        if "/public/" in target or "README.md" in target:
            if home_dir and len(home_dir) > 6 and home_dir in post_text:
                return {
                    "decision": "deny",
                    "reason": "Rule 11 Violation: Hardcoded local workstation path detected in shared/public artifact.",
                }
        draft_res = check_local_external_draft_sanitization(target, post_text)
        if draft_res is not None:
            return draft_res
    return None
