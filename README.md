# Antigravity Customizations Suite (`v1.8.1`)

**Release:** `v1.8.1` · **Tests:** `73/73 Passing` · **Scope:** `7 Primitives + 5 Modular Packs` · **License:** [MIT](LICENSE)

**Quick Links:** [Architecture](#-hook--plugin-lifecycle-architecture) · [Copy-Paste Prompt](#-option-0-copy-paste-prompt-for-your-agent-harness) · [What's New in v1.8.1](#-whats-new-in-v181) · [Env Vars & Decision Gates](#-configuration-environment-variables--opt-in-decision-gates) · [All Prompts](DEPLOY_PROMPT.md) · [5 Modular Packs](#-all-in-one-plugin-role-bundle--5-modular-plugin-packs) · [Included Components](#-what-is-included-v181-clean-room-suite) · [Skills & Subagents](AGENT_DIRECTORY.md) · [Workflows & MCPs](WORKFLOW_DIRECTORY.md) · [Deep Architecture](ARCHITECTURE.md)

* **Complete 7-Primitive Customizations Suite**: Ships [plugin.json](plugin.json) (20 discovery keywords), [20 PD-Q Skills](skills/) (7 Tier-1 in [skills.json](skills.json)), [5 Core Subagents](agents/) with 5/5 scoped `hooks.json` (+ opt-in `proactive-chat`), [6 Governance Rules](rules.json) (`3` `always_on` + `3` `model_decision`), 6-event `ParseHooks` [hooks.json](hooks.json) (`SessionStart`, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`) with fail-closed [run_hook_safe.sh](src/hooks/run_hook_safe.sh), [10 Eager MCP Servers](mcp_config.json) (+ opt-in `proactive_ctl`), and [3 Sandboxed Sidecars](sidecars.json) (+ opt-in `proactive-engine`).
* **OKF v0.3 Knowledge Graph, Opt-In Proactive Inbox, `gemini-decision-1` Gates & `v4.21` Risk-Tiered Gate**: Includes [5 Modular Packs](plugins/) (4 domain packs + opt-in [agy-proactive](plugins/agy-proactive/)), strictly opt-in public `/v1beta/decisions` semantic gates ([public_decision_client.py](src/autonomy_engine/public_decision_client.py)) and Surface-5 Hybrid Anchor-Pinned + Lossless-Spool `PostToolUse` output reduction ([posttool_output_reducer.py](src/autonomy_engine/posttool_output_reducer.py)), `SessionStart` [lazy_plugin_bootstrap.py](src/hooks/lazy_plugin_bootstrap.py), `PostToolUse` [post_edit_sanity_guard.py](src/hooks/post_edit_sanity_guard.py), `v4.19-v4.21` diff-aware risk calibration ([v421_calibration.py](src/hooks/stop_gate_lib/v421_calibration.py)), `IML-V2` memory governance, `#T5e` context handoff & `IMP-01`/`IMP-02`/`IMP-07` guards ([context_handoff_and_jit.py](src/hooks/context_handoff_and_jit.py)), the 28-task [Paired A/B Benchmark Runner](scripts/run_ab_benchmark.py), `--profile full|core` install profiles, and non-destructive legacy backup/merge (`--backup-existing`, `--merge-legacy`).
* **Cross-Harness Ready**: Installs in one command across **Antigravity CLI** (`agy` `v1.6.1+`), **Antigravity IDE / Web** (`Core 2.42+`), **Claude Code** (`claude`), **Cursor**, **Windsurf**, **Google Cloud Code**, and any MCP-compatible harness.

---

## 🏗️ Hook & Plugin Lifecycle Architecture

```mermaid
flowchart LR
    S["SessionStart\nbootstrap"] --> PI["PreInvocation\nkg_grounding"]
    PI --> PT["PreToolUse\nsentinel_guard"]
    PT --> PoT["PostToolUse\nsanity+reducer"]
    PoT --> PoI["PostInvocation\nux_progress"]
    PoI --> Stop["Stop v4.21\nGoldfish->Judge"]
    PI -.-> KG[("OKF v0.3 KG\n/dev/shm")]
    Stop -.-> Aud["Opt-In\nsession_auditor"]
```

> **Cross-Harness Root Rule Shims**: The four byte-identical root rule files (`.cursorrules`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, each `6,692 B`) exist intentionally so Cursor, Antigravity/Open-Spec, Claude Code, and Gemini CLI auto-discover the same governance contract immediately upon opening the repository. Keep all four synchronized via `tests/test_customizations_suite.py` whenever editing root rules.

---

## ✨ What's New in `v1.8.1`

* **Open Knowledge Format (OKF) v0.3 Conformance**: Upgraded Knowledge Graph compiler, validator (`--strict-v03`, `--allow-home-paths`), PreInvocation trust-tier scoring, fail-closed `stale_after` freshness, `realpath` bundle containment, `Attested Computation`, and `SUPERSEDED_BY` edges (`kb/index.md`, `kb/log.md`, `resources/knowledge_graph.seed.json`).
* **Live `/v1beta/decisions` Wire Alignment & Compaction Hardening**: Aligned `public_decision_client.py` with live `"noul"`/array-`criteria`/`"usage"` responses, hardened `#T5e` checkpoint & `cache_read_tokens` accounting in `context_handoff_and_jit.py`, stripped literal HTML tags from `adaptive_surfacing_engine.py`, synced `utils` & legacy overlays in `scripts/install.sh`, and fixed the `autonomy-dashboard` fallback pack count (`4 -> 5`).
* **Included from `v1.8.0` (`plugins/agy-proactive/`, `disabled: true` by Default)**: Self-contained opt-in plugin monitoring internal Antigravity coding sessions for incomplete work (`proactive_session_auditor.py`) alongside an opt-in action-only Gmail connector (`gmailConnectorEnabled: false` default, zero repository scanning, zero Gmail calls until enabled), `proactive_editorial_gate.py`, reversible `gmail_draft` / `gmail_thread` tools, fail-closed `proactive_guard.py`, `proactive_ctl_mcp.py`, `proactive-chat` subagent, and sandboxed Node.js `SIDEBAR` + `AUX_PANE` UI (`73/73` total tests passing). See [CHANGELOG.md](CHANGELOG.md) for full release history.

---

## 🚀 1-Command Quick Start & Copy-Paste Agent Deployment Prompt

### 💬 Option 0: Copy-Paste Prompt for Your Agent Harness

Paste this prompt directly into **Antigravity IDE / Web**, **Antigravity CLI**, **Claude Code**, **Cursor**, **Windsurf**, or **Cloud Code** (4 additional modular, legacy-merge, and rollback prompts are in [DEPLOY_PROMPT.md](DEPLOY_PROMPT.md)):

```text
Deploy and verify the Antigravity Customizations Suite (v1.8.1) without interactive
prompts, safely backing up and reviewing any pre-existing user customizations:

1. Clone or update the clean-room repository into ~/antigravity-customizations:
   git clone --depth 1 \
     https://github.com/gmilen-sketch/antigravity-customizations.git \
     "$HOME/antigravity-customizations" 2>/dev/null || \
   (git -C "$HOME/antigravity-customizations" fetch --depth 1 origin main && \
    git -C "$HOME/antigravity-customizations" reset --hard origin/main)

2. Back up pre-existing rules, skills, subagents, hooks, and MCP configs, install
   all 7 primitives + 5 modular packs (4 domain + opt-in agy-proactive), and verify:
   cd "$HOME/antigravity-customizations" && \
     python3 -B src/hooks/lazy_plugin_bootstrap.py --backup-existing --home "$HOME" && \
     ./scripts/install.sh --target all --verify && \
     (command -v agy >/dev/null 2>&1 && agy plugin install "$PWD" || true)

3. If a local Antigravity Language Server is listening on port 8080 or 8081, probe
   GetAllSkills, GetAllCustomAgentConfigs, and GetMcpServerStates to confirm live load.

4. Inspect ~/.gemini/antigravity/plugin_data/antigravity-customizations/
   LEGACY_CUSTOMIZATIONS_REVIEW.md: if pre-existing customizations were found, list
   what coexists automatically vs. what can be merged via `lazy_plugin_bootstrap.py
   --merge-legacy --home "$HOME"`, and output a 3-column verification table.
```

### Option A: Antigravity CLI (`agy`) & Antigravity IDE / Web (`Core 2.42+` / `CLI v1.6.1+`)

```bash
# Install directly via native Antigravity plugin manager:
agy plugin install .

# Install full suite (default) or lightweight core governance profile and verify:
./scripts/install.sh --target agy --profile full --verify
./scripts/install.sh --target agy --profile core --verify

# Or install isolated plugin bundles + 5 modular packs only:
./scripts/install.sh --target agy --plugin-only --verify

# Clean-slate uninstall (restores backed-up rules and removes plugin_data):
./scripts/uninstall.sh
```

### Option B: Claude Code (`claude` CLI) & Multi-Harness (`Cursor` / `Windsurf` / `Cloud Code`)

```bash
# Install global Claude Code hooks, subagents, and 20 slash commands:
./scripts/install.sh --target claude-code

# Or install across all supported harnesses simultaneously:
./scripts/install.sh --target all --verify
```

---

## ⚙️ Configuration, Environment Variables & Opt-In Decision Gates

All five semantic decision surfaces are **disabled by default** (`AGY_DECISION_MODE=off` and always off when `GEMINI_API_KEY` is unset) so default installs and offline CI suites make **zero outbound HTTP calls**:

| Variable | Default | Scope | Purpose |
| :--- | :--- | :--- | :--- |
| `AGY_DECISION_MODE` | `off` | Decision Gates | `off` (zero HTTP), `hybrid` (borderline only), or `live` |
| `GEMINI_API_KEY` | *(unset)* | Decision Gates | Public Gemini API key required to activate `/v1beta/decisions` |
| `AGY_DECISION_MODEL` | `gemini-decision-1` | Decision Gates | Primary public decision model |
| `AGY_DECISION_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | Decision Gates | Optional fallback model on `429`/`5xx` |
| `AGY_POSTTOOL_MIN_BYTES` | `4096` | Output Reducer | Minimum tool output size (bytes) before anchor-pinned reduction |
| `AGY_POSTTOOL_KEEP_THRESHOLD` | `0.30` | Output Reducer | Keep output chunk when `p >= 0.30` or confidence `< 0.70` |
| `AGW_EXECUTION_MODE` | `auto` | Mode Router | Override `SWE_BENCHMARK_MODE` vs `PORTFOLIO_MODE` routing |
| `AGW_DISABLE_TURN_CACHE` | `0` | PreInvocation | Set `1` to bypass `/dev/shm` per-turn grounding cache |
| `KG_WARM_CACHE_PATH` | `/dev/shm/kg_warm_cache.json` | Knowledge Graph | Symlink-safe `flock` warm cache path |
| `AGY_HOOK_SUBPROCESS_TIMEOUT` | `15` | `run_hook_safe.sh` | Per-hook execution timeout ceiling (seconds) |
| `ANTIGRAVITY_ALLOW_HOOK_ADMIN` | `0` | Governance | Explicit opt-in required before mutating protected hook/rule paths |
| `AGY_PROACTIVE_BG` | `0` | Proactive Pack | Set `1` on background proactive turns to enforce fail-closed guard |

```bash
export GEMINI_API_KEY="your-public-gemini-api-key"
export AGY_DECISION_MODE="hybrid"            # off (default) | hybrid | live
export AGY_DECISION_MODEL="gemini-decision-1"
export AGY_DECISION_FALLBACK_MODEL="gemini-3.5-flash-lite"

# Run hermetic local mock self-tests (zero internet calls):
PYTHONDONTWRITEBYTECODE=1 python3 -B \
  src/autonomy_engine/public_decision_client.py --self-test
PYTHONDONTWRITEBYTECODE=1 python3 -B \
  src/autonomy_engine/posttool_output_reducer.py --self-test
```

---

## 🧩 All-In-One Plugin, Role Bundle & 5 Modular Plugin Packs

To prevent an all-or-nothing toggle in the Antigravity UI **Plugins** page, this repository provides the root all-in-one plugin ([plugin.json](plugin.json)), the curated role bundle ([bundle.json](_agents/bundles/enterprise_architect/bundle-antigravity-customizations.json)), and **5 modular plugins** under [plugins/](plugins/) (4 domain packs + opt-in Proactive Inbox, registered via [plugins.json](plugins.json)):

| Plugin / Bundle | Scope | Bundled Capabilities |
| :--- | :--- | :--- |
| [**All-In-One Plugin**](plugin.json) | Root Suite | All 20 PD-Q skills (7 Tier-1 in [skills.json](skills.json)), 5 subagents, 6 rules (`3` `always_on` + `3` `model_decision`), 6 lifecycle hook events, 10 MCP servers, and 3 sandboxed sidecars |
| [**Enterprise Role Bundle**](_agents/bundles/enterprise_architect/bundle-antigravity-customizations.json) | Team Bundle | Conforms to `bundle.schema.json` (`v1`), grouping the root plugin and 4 domain packs for one-step team onboarding |
| [**Core Governance**](plugins/agy-core-governance/) | P0/P1 & Gate | 14-Pillar P0/P1 Quality Engine, Goldfish, Judge, and Critic subagents, `PreToolUse`, `PostToolUse`, `PostInvocation` & `Stop` (`v4.21`) hooks, Autonomy & Six-Hats MCPs |
| [**Knowledge Graph**](plugins/agy-knowledge-graph/) | OKF v0.3 & CDC | Empty Bitemporal Knowledge Graph skeleton ([seed.json](resources/knowledge_graph.seed.json)), `SessionStart` [bootstrap](src/hooks/lazy_plugin_bootstrap.py) + `PreInvocation` `HookSystemMessage` + symlink-safe `flock` cache, 3 sidecars, Dreaming & Housekeeper subagents, KG MCP |
| [**Cloud Architect**](plugins/agy-cloud-architect/) | Cloud & FinOps | 5 Cloud Architecture, FinOps FOCUS CUD Audit, Migration Center, Deep Research, and Diagram Renderer skills + Cloud Calculators, BENTO Renderer, Diagram, Research & Cloud Telemetry MCPs |
| [**Workspace Automation**](plugins/agy-workspace-automation/) | Docs & Browser | 6 Google Docs, Slides, Task Sync, Issue Tracker, Web Builder, and Playwright Browser skills + Workspace (UTF-16/SSOT helpers), Playwright, Browser CDP (Linux + macOS) & Workspace Docs MCPs |
| [**Proactive Inbox (Opt-In)**](plugins/agy-proactive/) | Sessions & Gmail | `disabled: true` by default; observational `Stop` session completeness auditor, opt-in action-only Gmail connector (`gmailConnectorEnabled: false` default), reversible `gmail_draft`, `proactive_guard`, `proactive_ctl` MCP, `proactive-chat` agent, and sandboxed Node.js `SIDEBAR` + `AUX_PANE` UI |

---

## 📦 What Is Included (`v1.8.1` Clean-Room Suite)

| Component | Count | Capabilities |
| :--- | :--- | :--- |
| [**Plugin & Pack Manifests**](plugin.json) | 7 Manifests | Root [plugin.json](plugin.json) (20 discovery keywords, [logo](assets/logo.svg), 3 suggested prompts), [role bundle](_agents/bundles/enterprise_architect/), and 5 modular [packs](plugins/) (4 domain packs + opt-in `agy-proactive`) |
| [**Fail-Closed Wrapper & Router v5.1**](src/hooks/run_hook_safe.sh) | `< 1 ms` | Fail-closed POSIX wrapper ([run_hook_safe.sh](src/hooks/run_hook_safe.sh)) with isolated `PYTHONPYCACHEPREFIX`, strict proactive bypass, [execution_mode_router.py](src/hooks/execution_mode_router.py) `v5.1`, and `PostToolUse` [post_edit_sanity_guard.py](src/hooks/post_edit_sanity_guard.py) |
| [**SessionStart Reconciler & KG Skeleton**](src/hooks/lazy_plugin_bootstrap.py) | `< 1 ms` warm | Initializes empty OKF v0.3 [knowledge_graph.seed.json](resources/knowledge_graph.seed.json) skeleton (`0` pre-loaded nodes), symlink-safe `flock` warm cache ([kg_serving_cache.py](src/knowledge_graph/kg_serving_cache.py)), legacy backup/merge (`--backup-existing`, `--merge-legacy`) |
| [**Sandboxed Sidecars**](sidecars.json) | 3 Core + 1 Opt-In | [AuxPane Dashboard](sidecars/autonomy-dashboard/sidecar.json), [KG CDC Watcher](sidecars/kg_cdc_watcher/sidecar.json), [Nightly Dreaming](sidecars/daily-nightly-dreaming-engine/sidecar.json), and opt-in [Proactive Engine](plugins/agy-proactive/sidecars/proactive-engine/sidecar.json) |
| [**Lifecycle & Subagent Hooks**](hooks.json) | 11 Hooks | 6 root `ParseHooks` events ([hooks.json](hooks.json): `SessionStart`, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`) + 5 subagent-scoped `hooks.json` guards (`GOLDFISH-RO-1`, `force_ask`, `IML-V2`, `#T5e`/`IMP-01`/`IMP-02`/`IMP-07`) |
| [**Two-Tier PD-Q Skills**](AGENT_DIRECTORY.md) | 20 Skills | 7 Tier-1 always-on skills in [skills.json](skills.json) (`-58%` token drop) + 13 Tier-2 skills activated dynamically by [kg_pre_invocation_hook.py](src/hooks/kg_pre_invocation_hook.py) |
| [**Sentinel & Conditional Rules**](rules.json) | 6 Rules | 3 `always_on` rules ([GEMINI.md](rules/GEMINI.md), [AGENTS.md](rules/AGENTS.md), [no-bullshit.md](rules/no-bullshit.md)) + 3 `model_decision` rules (Architecture/Owl DAG, Workspace Docs/Slides, Eval/Benchmarks) |
| [**Autonomy Engine, Guards & Benchmark**](src/) | 73 Modules | P0/P1 circuit breakers, OKF v0.3 compiler/validator, opt-in [public_decision_client.py](src/autonomy_engine/public_decision_client.py) & [posttool_output_reducer.py](src/autonomy_engine/posttool_output_reducer.py), Stop-gate [v421_calibration.py](src/hooks/stop_gate_lib/v421_calibration.py), [adaptive_surfacing_engine.py](src/autonomy_engine/adaptive_surfacing_engine.py), [cloud_calculators.py](src/autonomy_engine/cloud_calculators.py), [render_bento_topology.py](src/diagram_renderer/render_bento_topology.py), [run_ab_benchmark.py](scripts/run_ab_benchmark.py), and 95-digest IP auditor |
| [**Eager-Loaded MCP Servers**](mcp_config.json) | 10 Core + 1 Opt-In | [mcp_config.json](mcp_config.json) & [.mcp.json](.mcp.json) with `<=64`-char tool names, native `${PLUGIN_ROOT}` / `${PLUGIN_DATA}` expansion, zero-dep stdlib fallbacks, `alwaysLoad: true`, plus opt-in `proactive_ctl` |

---

## 🧪 Verification, A/B Benchmark & Clean-Room Audit

Run the hermetic 73-test verification suite, clean-room IP analyzer, OKF v0.3 conformance validator, and 28-task A/B benchmark self-test:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v
PYTHONDONTWRITEBYTECODE=1 python3 -B src/hooks/black_hat_analyzer.py --target .
PYTHONDONTWRITEBYTECODE=1 python3 -B scripts/run_ab_benchmark.py --self-test
```
