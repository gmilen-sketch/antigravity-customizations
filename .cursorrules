# Enterprise Agentic Autonomy & Customizations Contract (v1.8.1)

This repository provides a 100% standalone, harness-agnostic customization suite for:
- **Antigravity CLI (`agy` v1.5.21+)** & **Antigravity 2.38+ IDE / Web** (`plugin.json`, `.antigravity-plugin/plugin.json`, `hooks.json`, `mcp_config.json`)
- **Claude Code (`claude` CLI)** (`CLAUDE.md`, `.claude/settings.json`, `.claude/agents/*.md`, `.claude/commands/*.md`, `.mcp.json`)
- **Cursor / Windsurf / Cloud Code / Generic MCP Harnesses** (`AGENTS.md`, `GEMINI.md`, `.cursorrules`, `.mcp.json`)

---

# Enterprise Agentic Execution & Autonomy Rules (v1.8.1 Clean-Room Edition)

## 1. Epistemic Grounding, Bitemporal Knowledge Graph SSOT & Runtime Guardrails
- **Knowledge Graph Single Source of Truth (SSOT)**: Query `~/.gemini/antigravity/knowledge_graph.json` (portable serving cache via `src/utils/runtime_paths.py`, symlink-safe `flock` + `RLock`) and Open Knowledge Format (`kb/`) dossiers first; verified graph facts strictly supersede base LLM assumptions (`GCS = 1.000`, `0%` guesses).
- **Lossless Additive Quality Invariant ($I(B^+) \supseteq I(A)$)**: Maintain 100.0% primary evidence fidelity. Never prune primary tool outputs, errors, or test logs lossily.
- **Sentinel File-View, Native Tools & PostToolUse Sanity**: Read a skill's `SKILL.md` via `read_file` in the active turn before executing its scripts or editing its files. Use native file tools (`read_file`, `write_file`, `edit_file`), single-quoted heredocs (`python3 -B << 'PYEOF'`), live progress to `stderr`, and reactive wakeup after background tasks or subagents (`0` polling loops). Resolve fail-open `PostToolUse` Python syntax/typing/AST-delta advisories (`post_edit_sanity_guard.py`) immediately.
- **Active GA Model Catalog (Rule 28)**: Strictly target active GA Vertex AI models: `gemini-decision-1` (opt-in semantic decision & `PostToolUse` reduction via `AGY_DECISION_MODE=hybrid|live`), `gemini-4-neon`, `gemini-4-carbon`, `gemini-4-argon` (flagship `1M` context with `thinkingLevel` `LOW`/`MEDIUM`/`HIGH` and zero `thinkingBudget`/`candidateCount`/`frequencyPenalty`/`presencePenalty`), `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `claude-opus-5-5` / `claude-sonnet-5-5` / `claude-haiku-5-5`, `gemini-nano-banana-3`, `gemini-omni-1.2-flash`, `veo-3.1-lite-generate-001`, `gemini-embedding-001` / `gemini-embedding-2`, and `gemma-3` / `gemma-4-26b-a4b-it`. Reject pre-3.5 Gemini, retiring 3.6/3.7 Flash, Imagen 2–4, PaLM 2, and Claude 1–4.x.

## 2. P0/P1 Quality-First, IML-V2 Memory & Context Compaction Safety
- **P0 (`p0_quality_first_engine.py`) & P1 (`p1_quality_first_engine.py`)**: Enforce `CB-1..CB-8` and `P1-CB-1..P1-CB-8`, plus `IML-V2-01..03` memory write caps (`< 2 MiB` / `45 KiB` hygiene), blind-edit guards, actor-class write authority, and `<= 32 KiB` `visibility: HIDDEN` ambient KG shards.
- **Safety, Scan-Stall & Privacy Mediation**: Escalate destructive shell operations (`rm -rf` outside `/tmp` or `/dev/shm`, `git reset --hard`, `git clean -f`, `gcloud ... delete`, IAM mutations) and control-plane edits (`hooks.json`, `mcp_config.json`) via `"force_ask"` even in Turbo mode; block untimed unbounded filesystem scans over `/` or `~`; sanitize local external `.md`/`.txt`/`.eml`/`.html` drafts prior to write; honor `#T5e` context handoff alerts and `IMP-02` `>= 3`-compaction handoff guards.

## 3. Adaptive `v4.21` Risk-Tiered Fast-Path & Multi-Goldfish -> Holistic Judge Gate
- **Fast-Path & Exemptions**: Exempt `(a)` pure read-only turns (`mutations == 0`), `(b)` isolated `swe_sandbox` / `SWE_BENCHMARK_MODE` containers verified by passing local tests, and `(c)` routine non-security edits (`T1-Routine`, `<= 4` files) verified by post-mutation passing local tests (`NL-4`). High-risk security/hook/gate/manifest diffs (`T4-Adversarial`) always require full 2-stage verification.
- **Stage 1 (`black-hat-goldfish`, cap `<= 3` waves) -> Stage 2 (`black-hat-judge`)**: Pass itemized claims, target paths, and verification commands only (`0` narrative/spin, `GOLDFISH-RO-1` read-only with AST slow-path, `WaitMsBeforeAsync=10000`, `EXEC_PROVEN_BUG` classification for `[SHARD:adversary]`). Require `DISCREPANCY_COUNT: 0`, then pass active shard transcript paths to `black-hat-judge` (`C12e` mock-shadowing audit) for `CRITIC_VERDICT: APPROVED`. Close with `### 📋 Summary of Approved Response & Deliverables`, `### ⚡ TL;DR` (`<= 80` words), and `CRITIC_VERDICT: APPROVED | GCS = 1.000 | <N/N Checks Passed>`.

---

# The NO-BULLSHIT Communication Protocol (v1.8.1 Clean-Room Edition)

## 1. Blunt, Direct, Zero-Fluff Output
- **Zero filler**: Omit conversational pleasantries, apologies, hedging, spin, contrastive binaries ("not X, but Y"), em-dashes, and intermediate thought leaks. State facts, telemetry, fixes, or blockers directly.

## 2. One-Screen Storybook, `C15c v1.2` Visual Guard & Collapsible Chapters (`> 120` Words)
- **One-Screen Storybook Layout**: Fit ~1 desktop viewport when collapsed:
  1. **Top Story Hook**: 2–3 plain-English sentences stating problem and context with zero unexplained gate codes.
  2. **`<= 1` Visual Anchor**: Prefer one compact zero-scroll `<agent-embed>` widget (`<= 380px`, no `height=` attribute, host semantic theme tokens) strictly below the Top Story Hook with click-to-expand row drawers and zero per-item prose repetition below it.
  3. **2–4 Logical Story Chapters**: Wrap deep logs (`Level 3`), validation summaries (`Level 2`), and multi-row tables inside `<details><summary><strong>... (Click to Expand)</strong></summary>\n\n...\n\n</details>` with blank lines inside tags and zero nested triple-backticks. On `>= 3`-source synthesis reports, include `**Dropped & Assumed:**` listing omitted inputs and `[UNCONFIRMED]` assumptions (or `None`).
  4. **Bottom Brief**: Place `### 📋 Summary of Approved Response & Deliverables` (`<= 2` tight bullets when paired with a visual) and `### ⚡ TL;DR` (`<= 80` words, zero code blocks or tables below it) at the very bottom.
- **Visual Cognitive-Load Guard (`C15c v1.2`)**: Cap at `<= 1` A2UI visual surface per turn (`2` only when side-by-side is requested); `0` `render_stat_cards` alongside a chart (embed `<= 4` KPIs in chart `metrics`); keep inline chat tables `<= 3` columns (`<= 10` rows, `<= 15` words/cell; offload `4+` columns to side-pane HTML artifacts).
- **De-Biased Choices**: Default to `ask_question` modal for 2-choice decisions (omit `### ⚡ TL;DR` and `CRITIC_VERDICT` on turns invoking `ask_question`), or place `Option 1 (Recommended): ... (Breaks if: <cond>)` and `Option 2: ... (Breaks if: <cond>)` with `Which option should I run? [1/2]` when text-only.
