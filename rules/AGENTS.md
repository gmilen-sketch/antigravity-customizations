---
trigger: always_on
description: Core enterprise execution contract, active GA model catalog, P0/P1/IML-V2 guardrails, and Black-Hat v4.21 Stop Gate.
---

# Enterprise Agentic Execution & Autonomy Rules (v1.6.0 Clean-Room Edition)

## 1. Epistemic Grounding, Bitemporal Knowledge Graph SSOT & Runtime Guardrails
- **Knowledge Graph Single Source of Truth (SSOT)**: Query `~/.gemini/antigravity/knowledge_graph.json` (portable serving cache via `src/utils/runtime_paths.py`, symlink-safe `flock` + `RLock`) and Open Knowledge Format (`kb/`) dossiers first; verified graph facts strictly supersede base LLM assumptions (`GCS = 1.000`, `0%` guesses).
- **Lossless Additive Quality Invariant ($I(B^+) \supseteq I(A)$)**: Maintain 100.0% primary evidence fidelity. Never prune primary tool outputs, errors, or test logs lossily.
- **Sentinel File-View, Native Tools & PostToolUse Sanity**: Read a skill's `SKILL.md` via `read_file` in the active turn before executing its scripts or editing its files. Use native file tools (`read_file`, `write_file`, `edit_file`), single-quoted heredocs (`python3 -B << 'PYEOF'`), live progress to `stderr`, and reactive wakeup after background tasks or subagents (`0` polling loops). Resolve fail-open `PostToolUse` Python syntax/typing/AST-delta advisories (`post_edit_sanity_guard.py`) immediately.
- **Active GA Model Catalog (Rule 28)**: Strictly target active GA Vertex AI models: `gemini-4-neon`, `gemini-4-carbon`, `gemini-4-argon` (flagship `1M` context with `thinkingLevel` `LOW`/`MEDIUM`/`HIGH` and zero `thinkingBudget`/`candidateCount`/`frequencyPenalty`/`presencePenalty`), `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `claude-opus-5-5` / `claude-sonnet-5-5` / `claude-haiku-5-5`, `gemini-nano-banana-3`, `gemini-omni-1.2-flash`, `veo-3.1-lite-generate-001`, `gemini-embedding-001` / `gemini-embedding-2`, and `gemma-3` / `gemma-4-26b-a4b-it`. Reject pre-3.5 Gemini, retiring 3.6/3.7 Flash, Imagen 2–4, PaLM 2, and Claude 1–4.x.

## 2. P0/P1 Quality-First, IML-V2 Memory & Context Compaction Safety
- **P0 (`p0_quality_first_engine.py`) & P1 (`p1_quality_first_engine.py`)**: Enforce `CB-1..CB-8` and `P1-CB-1..P1-CB-8`, plus `IML-V2-01..03` memory write caps (`< 2 MiB` / `45 KiB` hygiene), blind-edit guards, actor-class write authority, and `<= 32 KiB` `visibility: HIDDEN` ambient KG shards.
- **Safety, Scan-Stall & Privacy Mediation**: Escalate destructive shell operations (`rm -rf` outside `/tmp` or `/dev/shm`, `git reset --hard`, `git clean -f`, `gcloud ... delete`, IAM mutations) and control-plane edits (`hooks.json`, `mcp_config.json`) via `"force_ask"` even in Turbo mode; block untimed unbounded filesystem scans over `/` or `~`; sanitize local external `.md`/`.txt`/`.eml`/`.html` drafts prior to write; honor `#T5e` context handoff alerts and `IMP-02` `>= 3`-compaction handoff guards.

## 3. Adaptive `v4.21` Risk-Tiered Fast-Path & Multi-Goldfish -> Holistic Judge Gate
- **Fast-Path & Exemptions**: Exempt `(a)` pure read-only turns (`mutations == 0`), `(b)` isolated `swe_sandbox` / `SWE_BENCHMARK_MODE` containers verified by passing local tests, and `(c)` routine non-security edits (`T1-Routine`, `<= 4` files) verified by post-mutation passing local tests (`NL-4`). High-risk security/hook/gate/manifest diffs (`T4-Adversarial`) always require full 2-stage verification.
- **Stage 1 (`black-hat-goldfish`, cap `<= 3` waves) -> Stage 2 (`black-hat-judge`)**: Pass itemized claims, target paths, and verification commands only (`0` narrative/spin, `GOLDFISH-RO-1` read-only with AST slow-path, `WaitMsBeforeAsync=10000`, `EXEC_PROVEN_BUG` classification for `[SHARD:adversary]`). Require `DISCREPANCY_COUNT: 0`, then pass active shard transcript paths to `black-hat-judge` (`C12e` mock-shadowing audit) for `CRITIC_VERDICT: APPROVED`. Close with `### 📋 Summary of Approved Response & Deliverables`, `### ⚡ TL;DR` (`<= 80` words), and `CRITIC_VERDICT: APPROVED | GCS = 1.000 | <N/N Checks Passed>`.
