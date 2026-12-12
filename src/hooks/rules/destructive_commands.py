#!/usr/bin/env python3
"""Rule: Destructive Command & Unbounded Filesystem Scan Interceptor (v1.6.0).

Role:
  PreToolUse Shell Safety & Scan-Stall Guard (`src/hooks/rules/destructive_commands.py`).

Purpose:
  Prevents unconfirmed execution of high-blast-radius destructive commands even
  when the agent runs under auto-execution / Turbo mode (`decision = "force_ask"`),
  covering separated `rm` flags (`-r -f`, `--recursive -f`), flag-prefixed `git`/`kubectl`/`bq`
  commands, and exempting ephemeral `/tmp` and `/dev/shm` scratch cleanup (including benign
  `2>/dev/null` redirections). Also enforces the Unbounded Filesystem Scan Guard
  (`check_unbounded_filesystem_scan`) blocking untimed recursive `find`, `grep -r`, `ls -R`,
  `du`, and inline Python `os.walk`/`Path.rglob` scans over heavy root/home trees.

How It Is Used:
  - Imported by `src/hooks/sentinel_dispatch.py` on `run_command` `PreToolUse` events.
"""

import posixpath
import re
import shlex
from typing import List, Optional

PATTERNS = [
    (r"\bgit\b(?:\s+(?:-[a-zA-Z0-9]+|--[a-z0-9-]+)(?:=\S+|\s+\S+)?)*\s+reset\b[^\n;|&]*\s--hard\b", "Destructive git working tree reset"),
    (r"\bgit\b(?:\s+(?:-[a-zA-Z0-9]+|--[a-z0-9-]+)(?:=\S+|\s+\S+)?)*\s+clean\b[^\n;|&]*(?:\s-[a-zA-Z]*f|\s--force\b)", "Untracked file purge (git clean -f)"),
    (r"\bbq\b[^\n;|&]*\brm\b", "BigQuery dataset/table deletion (bq rm)"),
    (
        r"\bgcloud\b[^\n;|&]*\b(?:delete|remove-iam-policy-binding|set-iam-policy)\b",
        "Destructive or IAM-mutating gcloud operation",
    ),
    (r"\bkubectl\b[^\n;|&]*\bdelete\b", "Kubernetes resource deletion (kubectl delete)"),
    (r"\bterraform\b[^\n;|&]*\bdestroy\b", "Terraform infrastructure teardown"),
    (r"\bdrop\s+database\b", "Database drop"),
    (r"\bdrop\s+table\b", "Table drop"),
    (r"\btruncate\s+table\b", "Table truncation"),
    (r"\bmkfs\b", "Filesystem formatting"),
    (r"\bdd\s+if=.*of=/dev/", "Raw disk write"),
]

_HEAVY_SCAN_ROOTS = frozenset({"/", "~", "$HOME", "${HOME}", "/home", "/usr", "/var", "/opt", "/mnt", "/Volumes"})
_BENIGN_REDIR_RE = re.compile(r"\s*(?:\d*>&\d+|\d*>\s*/dev/null)\b")
_WRAPPER_PROGS = frozenset({"env", "nice", "ionice", "command", "nohup", "sudo", "doas", "time", "stdbuf"})
_WRAPPER_VALUE_FLAGS_BY_PROG = {
    "env": frozenset({"-u", "--unset", "-C", "--chdir", "-S", "--split-string", "--argv0"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "ionice": frozenset({"-c", "--class", "-n", "--classdata", "-p", "-P", "-u"}),
    "sudo": frozenset({"-u", "--user", "-g", "--group", "-C", "-h", "--host", "-p", "--prompt", "-r", "--role", "-t", "--type", "-T"}),
    "doas": frozenset({"-u", "-C"}),
    "stdbuf": frozenset({"-i", "-o", "-e", "--input", "--output", "--error"}),
}
_PY_UNBOUNDED_WALK_RE = re.compile(
    r"""(?:"""
    r"""os\.walk\s*\(\s*(?:['"](?:/|~|/home|/usr|/var)['"]|os\.path\.expanduser\(\s*['"]~['"]\s*\)|Path\.home\(\s*\))"""
    r"""|Path\s*\(\s*(?:['"](?:/|~|/home|/usr|/var)['"]|os\.path\.expanduser\(\s*['"]~['"]\s*\))\s*\)\s*\.(?:rglob\s*\(|glob\s*\(\s*['"]\*\*)"""
    r"""|Path\.home\(\s*\)\s*\.(?:rglob\s*\(|glob\s*\(\s*['"]\*\*)"""
    r""")""",
    re.IGNORECASE,
)


def _strip_benign_redirs_and_tokenize(segment: str) -> List[str]:
    cleaned = _BENIGN_REDIR_RE.sub(" ", segment or "").strip()
    try:
        return shlex.split(cleaned)
    except ValueError:
        return cleaned.split()


def _unwrap_command_tokens(tokens: List[str], unwrap_timeout: bool = False) -> List[str]:
    idx = 0
    while idx < len(tokens):
        t = tokens[idx]
        prog = t.rsplit("/", 1)[-1]
        if unwrap_timeout and prog == "timeout":
            idx += 1
            while idx < len(tokens) and tokens[idx].startswith("-"):
                flag = tokens[idx]
                idx += 1
                if flag in ("-k", "-s", "--kill-after", "--signal") and idx < len(tokens):
                    idx += 1
            if idx < len(tokens) and re.fullmatch(r"\d+(?:\.\d+)?[smhd]?", tokens[idx]):
                idx += 1
            continue
        if prog in _WRAPPER_PROGS:
            vflags = _WRAPPER_VALUE_FLAGS_BY_PROG.get(prog, frozenset())
            idx += 1
            while idx < len(tokens):
                cur = tokens[idx]
                if cur == "--":
                    idx += 1
                    break
                if cur.startswith("-"):
                    idx += 1
                    if "=" not in cur and cur in vflags and idx < len(tokens):
                        idx += 1
                    continue
                if "=" in cur and not cur.startswith("/"):
                    idx += 1
                    continue
                break
            continue
        if "=" in t and not t.startswith("-") and not t.startswith("/"):
            idx += 1
            continue
        break
    return tokens[idx:]


def _inspect_rm_recursive_force(segment: str) -> Optional[bool]:
    """Returns None if not `rm -r -f`, True if scratch-only `/tmp/` or `/dev/shm/`, False if dangerous."""
    tokens = _unwrap_command_tokens(_strip_benign_redirs_and_tokenize(segment), unwrap_timeout=True)
    if not tokens or tokens[0].rsplit("/", 1)[-1] != "rm":
        return None
    has_r = False
    has_f = False
    operands: List[str] = []
    after_dd = False
    for tok in tokens[1:]:
        if not after_dd and tok == "--":
            after_dd = True
            continue
        if not after_dd and tok.startswith("--"):
            if tok == "--recursive":
                has_r = True
            elif tok == "--force":
                has_f = True
            continue
        if not after_dd and tok.startswith("-") and len(tok) > 1:
            if "r" in tok or "R" in tok:
                has_r = True
            if "f" in tok:
                has_f = True
            continue
        operands.append(tok.strip("\"'"))
    if not (has_r and has_f):
        return None
    if not operands:
        return False
    for op in operands:
        if ".." in op or "$" in op or "`" in op:
            return False
        norm_op = posixpath.normpath(op)
        if norm_op in ("/tmp", "/dev/shm", "/tmp/*", "/dev/shm/*"):
            return False
        if not (norm_op.startswith("/tmp/") or norm_op.startswith("/dev/shm/")):
            return False
    return True


def _is_heavy_root(tok: str) -> bool:
    raw = (tok or "").strip().strip("\"'")
    if not raw:
        return False
    if raw == "/":
        return True
    return raw.rstrip("/") in _HEAVY_SCAN_ROOTS


def check_unbounded_filesystem_scan(cmd: str) -> Optional[str]:
    """Blocks untimed recursive scans (`find`, `grep -r`, `ls -R`, `du`, `os.walk`) over heavy root/home trees."""
    if not cmd:
        return None
    if _PY_UNBOUNDED_WALK_RE.search(cmd):
        return "Unbounded Python recursive filesystem walk (`os.walk`/`Path.rglob`) over root or home directory blocked."

    for seg in re.split(r"(?:&&|\|\||[;\n|])", cmd):
        s = seg.strip()
        if not s:
            continue
        raw_tokens = _strip_benign_redirs_and_tokenize(s)
        if not raw_tokens:
            continue
        if raw_tokens[0].rsplit("/", 1)[-1] == "timeout":
            continue
        tokens = _unwrap_command_tokens(raw_tokens)
        if not tokens:
            continue
        prog = tokens[0].rsplit("/", 1)[-1]
        flags = [t for t in tokens[1:] if t.startswith("-")]
        operands = [t for t in tokens[1:] if not t.startswith("-") and not t.startswith("(")]

        if prog == "find":
            has_maxdepth = any(t in ("-maxdepth", "-prune") for t in tokens[1:])
            # Skip leading POSIX/GNU find options (-L/-H/-P/-O*/-D <arg>/-f <arg>/--) before collecting paths
            search_paths: List[str] = []
            fidx = 1
            while fidx < len(tokens):
                ft = tokens[fidx]
                if ft == "--":
                    fidx += 1
                    break
                if ft in ("-L", "-H", "-P") or re.fullmatch(r"-O[0-3]", ft):
                    fidx += 1
                    continue
                if ft in ("-D", "-f") and fidx + 1 < len(tokens):
                    fidx += 2
                    continue
                break
            while fidx < len(tokens):
                ft = tokens[fidx]
                if ft.startswith("-") or ft in ("(", "!", ","):
                    break
                search_paths.append(ft)
                fidx += 1
            if not has_maxdepth and any(_is_heavy_root(p) for p in search_paths):
                return (
                    f"Unbounded recursive filesystem scan detected (`{s[:90]}`). "
                    "Scope to a target subdirectory or add `-maxdepth` to prevent idle stalls."
                )
        elif prog in ("grep", "egrep", "fgrep"):
            is_recursive = any("r" in f or "R" in f or f == "--recursive" for f in flags)
            if is_recursive:
                has_pattern_flag = False
                grep_operands: List[str] = []
                gidx = 1
                after_dd = False
                while gidx < len(tokens):
                    gt = tokens[gidx]
                    if not after_dd and gt == "--":
                        after_dd = True
                        gidx += 1
                        continue
                    if not after_dd and gt.startswith("-"):
                        if gt.startswith("--regexp=") or gt.startswith("--file="):
                            has_pattern_flag = True
                        elif gt in ("-e", "-f", "--regexp", "--file"):
                            has_pattern_flag = True
                            gidx += 1
                        elif not gt.startswith("--") and any(ch in gt[1:] for ch in ("e", "f")):
                            has_pattern_flag = True
                            # Only consume next token if the FIRST 'e'/'f' flag is the final char (e.g. `-e`, `-re`, `-rf`)
                            ef_pos = min((i for i, ch in enumerate(gt[1:], 1) if ch in ("e", "f")))
                            if ef_pos == len(gt) - 1:
                                gidx += 1
                        elif gt in ("-m", "-A", "-B", "-C", "--include", "--exclude", "--exclude-dir", "--max-count", "--label"):
                            gidx += 1
                        gidx += 1
                        continue
                    grep_operands.append(gt)
                    gidx += 1
                path_ops = grep_operands if has_pattern_flag else grep_operands[1:]
                if any(_is_heavy_root(op) for op in path_ops):
                    return (
                        f"Unbounded recursive grep over heavy root detected (`{s[:90]}`). "
                        "Scope strictly to a specific repository or subdirectory."
                    )
        elif prog == "ls":
            if any("R" in f or f == "--recursive" for f in flags):
                if any(_is_heavy_root(op) for op in operands):
                    return f"Unbounded recursive `ls -R` over heavy root detected (`{s[:90]}`)."
        elif prog == "du":
            has_depth = any(f.startswith("--max-depth") or f == "-d" for f in flags)
            if not has_depth and any(_is_heavy_root(op) for op in operands):
                return f"Unbounded `du` traversal over heavy root detected (`{s[:90]}`); add `--max-depth=1` or scope path."
    return None


def check(tool: str, args: dict, ctx: Optional[dict] = None) -> Optional[dict]:
    if tool != "run_command":
        return None
    cmd = str(args.get("CommandLine") or args.get("command") or "")
    if not cmd:
        return None

    scan_err = check_unbounded_filesystem_scan(cmd)
    if scan_err:
        return {"decision": "deny", "reason": scan_err}

    for seg in re.split(r"(?:&&|\|\||[;\n|])", cmd):
        rm_state = _inspect_rm_recursive_force(seg)
        if rm_state is False:
            return {
                "decision": "force_ask",
                "reason": (
                    f"High-risk destructive command detected: '{seg.strip()[:80]}' "
                    "(Unbounded recursive deletion outside /tmp or /dev/shm). Explicit human confirmation required."
                ),
            }

    for pat, desc in PATTERNS:
        m = re.search(pat, cmd, re.IGNORECASE)
        if m:
            return {
                "decision": "force_ask",
                "reason": f"High-risk destructive command detected: '{m.group(0)}' ({desc}). Explicit human confirmation required.",
            }
    return None


check_destructive_commands = check
