#!/usr/bin/env python3
"""Rule 28: Deprecated / Prohibited Model & Lifecycle Residency Detector (v1.7.0).

Role:
  PreToolUse Model Catalog & Data-Residency Guard (`src/hooks/rules/deprecated_models.py`).

Purpose:
  Blocks invocation or configuration of retired or prohibited model slugs across
  both native (`write_file`, `edit_file`) and legacy (`write_to_file`,
  `replace_file_content`, `multi_replace_file_content`) file-mutation and shell tools.
  Updated for the active GA Gemini 4 / 3.8 / 3.5-Lite, Nano Banana 3, Veo 3.1 Lite,
  Gemma 4, and Claude 5.5 model catalog with rolling 60-day retirement and regional
  data-residency validation (`validate_model_retirement_and_residency_lifecycle`).

How It Is Used:
  - Imported by `src/hooks/sentinel_dispatch.py` on write/exec `PreToolUse` events.
  - Direct lifecycle audit: `validate_model_retirement_and_residency_lifecycle(model_id, region=...)`.
"""

import datetime
import re
from typing import Any, Dict, List, Optional

ACTIVE_GA_MODEL_CATALOG = {
    "flagship": ("gemini-4-neon", "gemini-4-carbon", "gemini-4-argon"),
    "balanced": ("gemini-4-hydrogen", "gemini-3.8-flash"),
    "high_qps": ("gemini-3.5-flash-lite",),
    "decision": ("gemini-decision-1",),
    "third_party": ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"),
    "media": ("gemini-nano-banana-3", "gemini-omni-1.2-flash", "veo-3.1-lite-generate-001"),
    "embeddings": ("gemini-embedding-001", "gemini-embedding-2"),
    "open_weights": ("gemma-3", "gemma-4-26b-a4b-it"),
}

BANNED = {
    r"\bgemini-1" + r"\.[05][-\w]*": "gemini-3.8-flash",
    r"\bgemini-2" + r"\.0-flash[-\w]*": "gemini-3.8-flash",
    r"\bgemini-2" + r"\.5-flash\b": "gemini-3.8-flash",
    r"\bgemini-2" + r"\.5-pro\b": "gemini-4-argon",
    r"\bgemini-3" + r"\.5-pro\b": "gemini-4-argon",
    r"\bgemini-3" + r"\.6-flash\b": "gemini-4-hydrogen",
    r"\bgemini-3" + r"\.7-flash\b": "gemini-3.8-flash",
    r"\bimagen-" + r"[234][-\w]*": "gemini-nano-banana-3",
    r"\b(text|chat|code)-" + r"bison[-\w]*": "gemini-3.8-flash",
    r"\btextembedding-" + r"gecko[-\w]*": "gemini-embedding-001",
    r"\btext-embedding-00" + r"[45]\b": "gemini-embedding-001",
    r"\bclaude-(1|2|3-0|3-5-" + r"sonnet|3-5-haiku|3-7-sonnet)[-\w]*": "claude-sonnet-5-5",
    r"\bclaude-(?:opus|sonnet)-" + r"4(?:-[0-9]+)?\b": "claude-opus-5-5",
}

NON_US_RESIDENCY_PREFIXES = ("europe-", "asia-northeast", "me-central")
DEFAULT_RETIREMENT_WINDOW_DAYS = 60

WRITE_AND_EXEC_TOOLS = frozenset({
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "Write",
    "Edit",
    "MultiEdit",
    "run_command",
})

FIELDS = ("Content", "content", "Replacement", "new_string", "CodeContent", "ReplacementContent", "CommandLine", "command")


def validate_model_retirement_and_residency_lifecycle(
    model_id: str,
    retirement_date_iso: Optional[str] = None,
    region: str = "",
    require_regional_residency: bool = False,
    now_utc: Optional[Any] = None,
    window_days: int = DEFAULT_RETIREMENT_WINDOW_DAYS,
) -> Dict[str, Any]:
    """Validates a model against banned slugs, rolling <=60d retirement windows, and regional residency."""
    mid = str(model_id or "").strip()
    reg = str(region or "").strip().lower()
    if isinstance(now_utc, datetime.datetime):
        today = now_utc.date()
    elif isinstance(now_utc, datetime.date):
        today = now_utc
    else:
        today = datetime.date.today()
    warnings: List[str] = []
    errors: List[str] = []

    for pat, successor in BANNED.items():
        if re.search(pat, mid, re.IGNORECASE):
            errors.append(f"Model '{mid}' is retired/prohibited; migrate to '{successor}'.")
            break

    if retirement_date_iso:
        try:
            ret_date = datetime.date.fromisoformat(str(retirement_date_iso).strip()[:10])
            days_left = (ret_date - today).days
            if days_left <= 0:
                errors.append(f"Model '{mid}' passed retirement date {ret_date.isoformat()}.")
            elif days_left <= int(window_days):
                warnings.append(
                    f"Model '{mid}' retires in {days_left}d ({ret_date.isoformat()} <= {window_days}d window); "
                    "plan migration before deploying."
                )
        except ValueError:
            warnings.append(f"Unparseable retirement_date_iso '{retirement_date_iso}'.")

    if require_regional_residency:
        if not reg or reg == "global":
            errors.append(
                f"Regional data-residency requested for '{mid}' but endpoint region is '{reg or 'unset'}' "
                "(global endpoints cannot guarantee regional residency)."
            )
        elif not reg.startswith(NON_US_RESIDENCY_PREFIXES) and not reg.startswith("us-"):
            warnings.append(f"Verify regional endpoint residency guarantees for region '{reg}'.")

    return {
        "valid": len(errors) == 0,
        "model_id": mid,
        "region": reg,
        "errors": errors,
        "warnings": warnings,
    }


def _collect_args_text(args: dict) -> str:
    parts = [str(args.get(f, "")) for f in FIELDS if args.get(f)]
    chunks = args.get("ReplacementChunks") or args.get("Edits") or args.get("edits") or []
    if isinstance(chunks, list):
        for ch in chunks:
            if isinstance(ch, dict):
                # Inspect strictly replacement/new text so migrating AWAY from retired slugs is allowed
                for k in ("ReplacementContent", "Replacement", "new_string"):
                    if ch.get(k):
                        parts.append(str(ch[k]))
    return "\n".join(parts)


def check(tool: str, args: dict, ctx: Optional[dict] = None) -> Optional[dict]:
    if tool not in WRITE_AND_EXEC_TOOLS:
        return None
    blob = _collect_args_text(args)
    if not blob:
        return None
    for pat, successor in BANNED.items():
        m = re.search(pat, blob, re.IGNORECASE)
        if m:
            return {
                "decision": "deny",
                "reason": (
                    f"Rule 28 violation: '{m.group(0)}' is deprecated or retired. "
                    f"Recommended GA successor: '{successor}'. Verify against active Vertex AI Model Garden "
                    f"endpoints before deploying."
                ),
            }
    return None
