#!/bin/sh
# ==============================================================================
# Role: Resilient Fail-Closed / Isolated-Bytecode Hook Wrapper (run_hook_safe.sh v1.6.0)
# Purpose: Executes Antigravity / Claude Code lifecycle hooks (`SessionStart`,
#   `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`)
#   under POSIX `/bin/sh` with:
#   1. Isolated bytecode caching (`PYTHONPYCACHEPREFIX` in `/dev/shm/agy_pyc_<uid>`
#      or `/tmp/agy_pyc_<uid>` — zero `.pyc` files written inside repo trees).
#   2. Native Proactive Swarm fast-path bypass (strictly `hideFromConversationList` /
#      `isProactive` / agent identity — never free-text conversation titles).
#   3. Fail-closed crash safety: `PreInvocation`/`PostInvocation`/`PostToolUse`/
#      `SessionStart` fail open (`{}`), `Stop` (`stop`) fails closed (`continue`),
#      observational `Stop` (`stop_open`) fails open (`allow`), and
#      `PreToolUse` fails closed (`force_ask`) on mutating, unknown, or malformed-JSON
#      inputs while keeping verified read-only tools fail-open (`allow`).
#   4. Clean stdout buffering so partial crashes never emit corrupt JSON.
# How It Is Used: Invoked by `hooks.json`, `plugins/*/hooks.json`, and
#   `agents/*/hooks.json` as:
#     /bin/sh ./src/hooks/run_hook_safe.sh [allow|pre_inv|stop|stop_open] ./src/hooks/<script>.py [args...]
# ==============================================================================

_uid="${USER:-agent}"
_pyc_dir="${AGY_PYCACHE_PREFIX:-/dev/shm/agy_pyc_${_uid}}"
if [ ! -d "$_pyc_dir" ] || [ ! -w "$_pyc_dir" ]; then
  mkdir -p "$_pyc_dir" 2>/dev/null || true
  if [ ! -d "$_pyc_dir" ] || [ ! -w "$_pyc_dir" ]; then
    _pyc_dir="/tmp/agy_pyc_${_uid}"
    mkdir -p "$_pyc_dir" 2>/dev/null || true
  fi
fi

export PYTHONSAFEPATH=1
if [ -d "$_pyc_dir" ] && [ -w "$_pyc_dir" ]; then
  unset PYTHONDONTWRITEBYTECODE
  export PYTHONPYCACHEPREFIX="$_pyc_dir"
else
  export PYTHONDONTWRITEBYTECODE=1
fi

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
MODE_ARG=""
case "${1:-}" in
  allow|pre_inv|stop|stop_open)
    MODE_ARG="$1"
    shift
    ;;
esac

TARGET_RAW="${1:-}"
if [ -z "$TARGET_RAW" ]; then
  printf '{}\n'
  exit 0
fi
shift

EVENT_MODE="$MODE_ARG"
if [ -z "$EVENT_MODE" ]; then
  for arg in "$TARGET_RAW" "$@"; do
    norm_arg="${arg#--event=}"
    case "$norm_arg" in
      SessionStart|session-start|PreInvocation|pre-invocation|PostInvocation|post-invocation|UserPromptSubmit|PostToolUse|post-tool-use)
        EVENT_MODE="pre_inv"
        ;;
      Stop|stop)
        EVENT_MODE="stop"
        ;;
      *lazy_plugin_bootstrap.py*|*kg_pre_invocation_hook.py*|*black_hat_in_progress_ux_hook.py*)
        EVENT_MODE="pre_inv"
        ;;
      *agent_stop_black_hat_gate.py*)
        EVENT_MODE="stop"
        ;;
    esac
  done
  if [ -z "$EVENT_MODE" ]; then
    EVENT_MODE="allow"
  fi
fi

BASE_NAME=$(basename -- "$TARGET_RAW")
RESOLVED=""
for CAND in \
  "$TARGET_RAW" \
  "$SCRIPT_DIR/$TARGET_RAW" \
  "$SCRIPT_DIR/$BASE_NAME" \
  "$HOME/.gemini/antigravity/bin/hooks/$BASE_NAME"; do
  if [ -n "$CAND" ] && [ -f "$CAND" ]; then
    RESOLVED="$CAND"
    break
  fi
done

exec python3 -S -c '
import json, os, subprocess, sys

mode = sys.argv[1]
resolved = sys.argv[2]
extra_args = sys.argv[3:]

raw_stdin = ""
try:
    if not sys.stdin.isatty():
        raw_stdin = sys.stdin.read()
except Exception:
    raw_stdin = ""

payload = {}
parse_failed = False
if raw_stdin.strip():
    try:
        parsed = json.loads(raw_stdin)
        if isinstance(parsed, dict):
            payload = parsed
        else:
            parse_failed = True
    except Exception:
        parse_failed = True

PROACTIVE_AGENT_PREFIXES = ("proactive_swarm", "proactive_prep", "forever_swarm")

def is_proactive(p):
    if not isinstance(p, dict):
        return False
    if p.get("hideFromConversationList") is True or p.get("isProactive") is True:
        return True
    for k in ("agentName", "agentType", "subagentType", "workflowId"):
        v = str(p.get(k) or "").strip().lower()
        if any(v == pref or v.startswith(pref + "_") or v.startswith(pref + "-") for pref in PROACTIVE_AGENT_PREFIXES):
            return True
    meta = p.get("metadata")
    if isinstance(meta, dict) and meta.get("hideFromConversationList") is True:
        return True
    return False

if not parse_failed and is_proactive(payload):
    if mode == "pre_inv":
        sys.stdout.write("{}\n")
    else:
        sys.stdout.write("{\"decision\":\"allow\"}\n")
    raise SystemExit(0)

READONLY_TOOLS = {
    "read_file", "view_file", "Read", "list_dir", "find_by_name",
    "grep_search", "search_web", "view_file_outline", "view_code_item",
}

def fallback_for(m, p, reason, bad_json):
    if m == "pre_inv":
        return {}
    if m == "stop_open":
        return {"decision": "allow"}
    if m == "stop":
        return {"decision": "continue", "reason": f"Stop hook error fallback (fail-closed): {reason}"}
    if bad_json:
        return {
            "decision": "force_ask",
            "reason": f"PreToolUse hook fallback (fail-closed on malformed JSON payload): {reason}",
        }
    tc = p.get("toolCall") if isinstance(p.get("toolCall"), dict) else {}
    tname = str(tc.get("name") or p.get("toolName") or p.get("tool_name") or "").strip()
    if tname and tname in READONLY_TOOLS:
        return {"decision": "allow"}
    tlabel = tname or "unknown"
    return {
        "decision": "force_ask",
        "reason": f"PreToolUse hook fallback (fail-closed for mutating/unknown tool `{tlabel}`): {reason}",
    }

if parse_failed and mode in ("allow", "stop", "stop_open"):
    sys.stdout.write(json.dumps(fallback_for(mode, payload, "malformed JSON stdin", True)) + "\n")
    raise SystemExit(0)

if not resolved or not os.path.isfile(resolved):
    sys.stdout.write(json.dumps(fallback_for(mode, payload, "hook script missing", parse_failed)) + "\n")
    raise SystemExit(0)

try:
    proc = subprocess.run(
        [sys.executable, resolved] + extra_args,
        input=raw_stdin,
        text=True,
        capture_output=True,
    )
    out = (proc.stdout or "").strip()
    if proc.returncode != 0 or not out:
        err_tail = (proc.stderr or "").strip().splitlines()[-1] if (proc.stderr or "").strip() else f"exit={proc.returncode}"
        sys.stdout.write(json.dumps(fallback_for(mode, payload, err_tail[:180], parse_failed)) + "\n")
        raise SystemExit(0)
    json.loads(out)
    sys.stdout.write(out + "\n")
except Exception as exc:
    sys.stdout.write(json.dumps(fallback_for(mode, payload, str(exc)[:180], parse_failed)) + "\n")
raise SystemExit(0)
' "$EVENT_MODE" "$RESOLVED" "$@"
