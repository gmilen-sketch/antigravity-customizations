# Antigravity Customizations Suite (v1.8.1)

**Release:** `v1.8.1` · **Tests:** `73/73 Passing` · **Scope:** `7 Primitives + 5 Modular Packs` · **License:** [MIT](LICENSE)

**Quick Links:** [Copy-Paste Prompt](#-option-0-copy-paste-prompt-for-your-agent-harness) · [What's New in v1.8.1](#-whats-new-in-v181) · [Opt-In Decision Gates](#-opt-in-gemini-decision-1-gates--posttooluse-reducer) · [All Prompts](DEPLOY_PROMPT.md) · [5 Modular Packs](#-all-in-one-plugin-role-bundle--5-modular-plugin-packs) · [Included Components](#-what-is-included-v181-clean-room-suite) · [Skills & Subagents](AGENT_DIRECTORY.md) · [Workflows & MCPs](WORKFLOW_DIRECTORY.md) · [Architecture](ARCHITECTURE.md)

* **Complete 7-Primitive Customizations Suite**: Ships [plugin.json](plugin.json) (20 discovery keywords), [20 PD-Q Skills](skills/) (7 Tier-1 in [skills.json](skills.json)), [5 Core Subagents](agents/) with 5/5 scoped `hooks.json` (+ opt-in `proactive-chat`), [6 Governance Rules](rules.json) (`3` `always_on` + `3` `model_decision`), 6-event `ParseHooks` [hooks.json](hooks.json) (`SessionStart`, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`) with fail-closed [run_hook_safe.sh](src/hooks/run_hook_safe.sh), [10 Eager MCP Servers](mcp_config.json) (+ opt-in `proactive_ctl`), and [3 Sandboxed Sidecars](sidecars.json) (+ opt-in `proactive-engine`).
* **Core 2.38+ Lifecycle, Opt-In Proactive Inbox, `gemini-decision-1` Gates & `v4.21` Risk-Tiered Gate**: Includes [5 Modular Packs](plugins/) (4 domain packs + opt-in [agy-proactive](plugins/agy-proactive/)), strictly opt-in public `/v1beta/decisions` semantic gates ([public_decision_client.py](src/autonomy_engine/public_decision_client.py)) and Surface-5 Hybrid Anchor-Pinned + Lossless-Spool `PostToolUse` output reduction ([posttool_output_reducer.py](src/autonomy_engine/posttool_output_reducer.py)), `SessionStart` [lazy_plugin_bootstrap.py](src/hooks/lazy_plugin_bootstrap.py), `PostToolUse` [post_edit_sanity_guard.py](src/hooks/post_edit_sanity_guard.py), `v4.19-v4.21` diff-aware risk calibration ([v421_calibration.py](src/hooks/stop_gate_lib/v421_calibration.py)), `IML-V2` memory governance, `#T5e` context handoff & `IMP-01`/`IMP-02`/`IMP-07` guards ([context_handoff_and_jit.py](src/hooks/context_handoff_and_jit.py)), the 28-task [Paired A/B Benchmark Runner](scripts/run_ab_benchmark.py), `--profile full|core` install profiles, and non-destructive legacy backup/merge (`--backup-existing`, `--merge-legacy`).
* **Cross-Harness Ready**: Installs in one command across **Antigravity CLI** (`agy` `v1.6.0+`), **Antigravity IDE / Web** (`Core 2.38+`), **Claude Code** (`claude`), **Cursor**, **Windsurf**, **Google Cloud Code**, and any MCP-compatible harness.

---

## ✨ What's New in `v1.8.1`

* **Open Knowledge Format (OKF) v0.3 Conformance**: Upgraded Knowledge Graph compiler, validator (`--strict-v03`, `--allow-home-paths`), PreInvocation trust-tier scoring, fail-closed `stale_after` freshness, `realpath` bundle containment, `Attested Computation`, and `SUPERSEDED_BY` edges (`kb/index.md`, `kb/log.md`, `resources/knowledge_graph.seed.json`).
* **Live `/v1beta/decisions` Wire Alignment & Compaction Hardening**: Aligned `public_decision_client.py` with live `"noul"`/array-`criteria`/`"usage"` responses, hardened `#T5e` checkpoint & `cache_read_tokens` accounting in `context_handoff_and_jit.py`, stripped literal HTML tags from `adaptive_surfacing_engine.py`, synced `utils` & legacy overlays in `scripts/install.sh`, and fixed the `autonomy-dashboard` fallback pack count (`4 -> 5`).

### Included from `v1.8.0`

* **Opt-In Proactive Inbox Plugin (`plugins/agy-proactive/`, `disabled: true` by Default)**: Ships a self-contained opt-in plugin monitoring internal Antigravity coding sessions for incomplete work (`kind: "incomplete_task"`) alongside an opt-in action-only Gmail connector (`gmailConnectorEnabled: false` by default, zero repository scanning, zero Gmail network calls until enabled).
* **Observational Session Completeness Auditor (`Stop`)**: Added [proactive_session_auditor.py](src/hooks/proactive_session_auditor.py) wired through `run_hook_safe.sh stop_open` (strictly non-blocking `{"decision": "allow"}`) to flag unresolved failing commands, unverified code edits, unresolved stub markers in edited files, and deferred-work caveats, auto-retiring items once a subsequent turn finishes cleanly.
* **Action-Only Gmail Summarization & Reversible Drafts**: Added [proactive_editorial_gate.py](src/autonomy_engine/proactive_editorial_gate.py) (dropping informational/FYI/digest/receipt/thank-you emails, extracting `actionType`/`actionSummary`/`deadlineHint`, 4-hour presence idle sleep, optional packed `gemini-decision-1` `noul` + `choice` gating) plus `gmail_thread` and reversible `gmail_draft` tools in [index.js](src/mcp_google_workspace/index.js).
* **Fail-Closed Safety Guard, Control MCP & Sandboxed Inbox UI**: Added [proactive_guard.py](src/hooks/proactive_guard.py) (blocking `gmail_send_email`, shell, browser, and `preferences.md` writes on `proactive_bg` turns), [proactive_ctl_mcp.py](src/mcp_servers/proactive_ctl_mcp.py), `proactive-chat` steering subagent, zero-dependency Node.js `SIDEBAR` + `AUX_PANE` Inbox UI ([main.mjs](plugins/agy-proactive/sidecars/proactive-engine/main.mjs)), and 6 hermetic unit + loopback E2E tests in [test_agy_proactive_sessions_gmail.py](tests/test_agy_proactive_sessions_gmail.py) (`62/62` total tests passing). See [CHANGELOG.md](CHANGELOG.md) for full details.

---

## ⚡ Opt-In `gemini-decision-1` Gates & `PostToolUse` Reducer

All five `v1.7.0` semantic decision surfaces are **disabled by default** (`AGY_DECISION_MODE=off` and always off when `GEMINI_API_KEY` is unset) so default installs and offline CI suites make **zero outbound HTTP calls**. Enable them selectively with your public Gemini API key:

```bash
export GEMINI_API_KEY="your-public-gemini-api-key"
export AGY_DECISION_MODE="hybrid"            # off (default) | hybrid | live
export AGY_DECISION_MODEL="gemini-decision-1"
export AGY_DECISION_FALLBACK_MODEL="gemini-3.5-flash-lite"  # optional 429/5xx fallback
export AGY_POSTTOOL_MIN_BYTES=4096           # minimum output size before reducing
export AGY_POSTTOOL_KEEP_THRESHOLD=0.30      # keep chunk if p>=0.30 or conf<0.70

# Run hermetic local mock self-tests (zero internet calls):
PYTHONDONTWRITEBYTECODE=1 python3 -B \
  src/autonomy_engine/public_decision_client.py --self-test
PYTHONDONTWRITEBYTECODE=1 python3 -B \
  src/autonomy_engine/posttool_output_reducer.py --self-test
```

---

## 🚀 1-Command Quick Start & Copy-Paste Agent Deployment Prompt

### 💬 Option 0: Copy-Paste Prompt for Your Agent Harness

Paste this prompt directly into **Antigravity IDE / Web**, **Antigravity CLI**, **Claude Code**, **Cursor**, **Windsurf**, or **Cloud Code** (4 additional modular, legacy-merge, and rollback prompts are in [DEPLOY_PROMPT.md](DEPLOY_PROMPT.md)):

```text
Deploy and verify the Antigravity Customizations Suite (v1.8.0) without interactive
prompts, safely backing up and reviewing any pre-existing user customizations:

1. Clone or update the clean-room repository into ~/antigravity-customizations:
   git clone --depth 1 \
     https://github.com/gmilen-sketch/antigravity-customizations.git \
     "$HOME/antigravity-customizations" 2>/dev/null || \
   (git -C "$HOME/antigravity-customizations" fetch --depth 1 origin main && \
    git -C "$HOME/antigravity-customizations" reset --hard origin/main)

2. Back up pre-existing rules, skills, subagents, hooks, and MCP configs, install
   all 7 primitives + 4 domain packs, and run the clean-room verification suite:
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

### Option A: Antigravity CLI (`agy`) & Antigravity IDE / Web (`Core 2.38+` / `CLI v1.6.0+`)

```bash
# Install directly via native Antigravity plugin manager:
agy plugin install .

# Install full suite (default) or lightweight core governance profile and verify:
./scripts/install.sh --target agy --profile full --verify
./scripts/install.sh --target agy --profile core --verify

# Or install isolated plugin bundles + 4 domain packs only:
./scripts/install.sh --target agy --plugin-only --verify

# Clean-slate uninstall (restores backed-up rules and removes plugin_data):
./scripts/uninstall.sh
```

### Option B: Claude Code (`claude` CLI)

```bash
# Install global Claude Code hooks, subagents, and 20 slash commands:
./scripts/install.sh --target claude-code

# Or run claude inside this repo (loads CLAUDE.md, settings.json, .mcp.json):
claude
```

### Option C: Cursor / Windsurf / Cloud Code / All Harnesses

```bash
# Install across all harnesses simultaneously:
./scripts/install.sh --target all --verify
```

---

## 🧩 All-In-One Plugin, Role Bundle & 5 Modular Plugin Packs

To prevent an all-or-nothing toggle in the Antigravity UI **Plugins** page, this repository provides the root all-in-one plugin ([plugin.json](plugin.json)), the curated role bundle ([bundle.json](_agents/bundles/enterprise_architect/bundle-antigravity-customizations.json)), and **5 modular plugins** under [plugins/](plugins/) (4 domain packs + opt-in Proactive Inbox, registered via [plugins.json](plugins.json)):

| Plugin / Bundle | Scope | Bundled Capabilities |
| :--- | :--- | :--- |
| [**All-In-One Plugin**](plugin.json) | Root Suite | All 20 PD-Q skills (7 Tier-1 in [skills.json](skills.json)), 5 subagents, 6 rules (`3` `always_on` + `3` `model_decision`), 6 lifecycle hook events, 10 MCP servers, and 3 sandboxed sidecars |
| [**Enterprise Role Bundle**](_agents/bundles/enterprise_architect/bundle-antigravity-customizations.json) | Team Bundle | Conforms to `bundle.schema.json` (`v1`), grouping the root plugin and 4 domain packs for one-step team onboarding |
| [**Core Governance**](plugins/agy-core-governance/) | P0/P1 & Gate | 14-Pillar P0/P1 Quality Engine, Goldfish, Judge, and Critic subagents, `PreToolUse`, `PostToolUse`, `PostInvocation` & `Stop` (`v4.21`) hooks, Autonomy & Six-Hats MCPs |
| [**Knowledge Graph**](plugins/agy-knowledge-graph/) | OKF v0.2 & CDC | Empty Bitemporal Knowledge Graph skeleton ([seed.json](resources/knowledge_graph.seed.json)), `SessionStart` [bootstrap](src/hooks/lazy_plugin_bootstrap.py) + `PreInvocation` `HookSystemMessage` + symlink-safe `flock` cache, 3 sidecars, Dreaming & Housekeeper subagents, KG MCP |
| [**Cloud Architect**](plugins/agy-cloud-architect/) | Cloud & FinOps | 5 Cloud Architecture, FinOps FOCUS CUD Audit, Migration Center, Deep Research, and Diagram Renderer skills + Cloud Calculators, BENTO Renderer, Diagram, Research & Cloud Telemetry MCPs |
| [**Workspace Automation**](plugins/agy-workspace-automation/) | Docs & Browser | 6 Google Docs, Slides, Task Sync, Issue Tracker, Web Builder, and Playwright Browser skills + Workspace (UTF-16/SSOT helpers), Playwright, Browser CDP (Linux + macOS) & Workspace Docs MCPs |
| [**Proactive Inbox (Opt-In)**](plugins/agy-proactive/) | Sessions & Gmail | `disabled: true` by default; observational `Stop` session completeness auditor, opt-in action-only Gmail connector (`gmailConnectorEnabled: false` default), reversible `gmail_draft`, `proactive_guard`, `proactive_ctl` MCP, `proactive-chat` agent, and sandboxed Node.js `SIDEBAR` + `AUX_PANE` UI |

---

## 📦 What Is Included (`v1.8.0` Clean-Room Suite)

| Component | Count | Capabilities |
| :--- | :--- | :--- |
| [**Plugin & Pack Manifests**](plugin.json) | 7 Manifests | Root [plugin.json](plugin.json) (20 discovery keywords, [logo](assets/logo.svg), 3 suggested prompts), [role bundle](_agents/bundles/enterprise_architect/), and 5 modular [packs](plugins/) (4 domain packs + opt-in `agy-proactive`) |
| [**Fail-Closed Wrapper & Router v5.1**](src/hooks/run_hook_safe.sh) | `< 1 ms` | Fail-closed POSIX wrapper ([run_hook_safe.sh](src/hooks/run_hook_safe.sh)) with isolated `PYTHONPYCACHEPREFIX`, strict proactive bypass, [execution_mode_router.py](src/hooks/execution_mode_router.py) `v5.1`, and `PostToolUse` [post_edit_sanity_guard.py](src/hooks/post_edit_sanity_guard.py) |
| [**SessionStart Reconciler & KG Skeleton**](src/hooks/lazy_plugin_bootstrap.py) | `< 1 ms` warm | Initializes empty [knowledge_graph.seed.json](resources/knowledge_graph.seed.json) skeleton (`0` pre-loaded nodes), symlink-safe `flock` warm cache ([kg_serving_cache.py](src/knowledge_graph/kg_serving_cache.py)), legacy backup/merge (`--backup-existing`, `--merge-legacy`) |
| [**Sandboxed Sidecars**](sidecars.json) | 3 Sidecars | [AuxPane Dashboard](sidecars/autonomy-dashboard/sidecar.json), [KG CDC Watcher](sidecars/kg_cdc_watcher/sidecar.json), and [Nightly Dreaming](sidecars/daily-nightly-dreaming-engine/sidecar.json), each declaring explicit `sandbox` limits and portable [runtime_paths.py](src/utils/runtime_paths.py) |
| [**Lifecycle & Subagent Hooks**](hooks.json) | 11 Hooks | 6 root `ParseHooks` events ([hooks.json](hooks.json): `SessionStart`, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`) + 5 subagent-scoped `hooks.json` guards (`GOLDFISH-RO-1`, `force_ask`, `IML-V2`, `#T5e`/`IMP-01`/`IMP-02`/`IMP-07`) |
| [**Two-Tier PD-Q Skills**](AGENT_DIRECTORY.md) | 20 Skills | 7 Tier-1 always-on skills in [skills.json](skills.json) (`-58%` token drop) + 13 Tier-2 skills activated dynamically by [kg_pre_invocation_hook.py](src/hooks/kg_pre_invocation_hook.py) |
| [**Sentinel & Conditional Rules**](rules.json) | 6 Rules | 3 `always_on` rules ([GEMINI.md](rules/GEMINI.md), [AGENTS.md](rules/AGENTS.md), [no-bullshit.md](rules/no-bullshit.md)) + 3 `model_decision` rules (Architecture/Owl DAG, Workspace Docs/Slides, Eval/Benchmarks) |
| [**Autonomy Engine, Guards & Benchmark**](src/) | 68 Modules | P0/P1 circuit breakers, opt-in [public_decision_client.py](src/autonomy_engine/public_decision_client.py) & [posttool_output_reducer.py](src/autonomy_engine/posttool_output_reducer.py), Stop-gate [v421_calibration.py](src/hooks/stop_gate_lib/v421_calibration.py), [adaptive_surfacing_engine.py](src/autonomy_engine/adaptive_surfacing_engine.py), [cloud_calculators.py](src/autonomy_engine/cloud_calculators.py), [render_bento_topology.py](src/diagram_renderer/render_bento_topology.py), [run_ab_benchmark.py](scripts/run_ab_benchmark.py), OKF SHACL + 1-hop diffusion, and 95-digest IP auditor |
| [**Eager-Loaded MCP Servers**](mcp_config.json) | 10 Servers | [mcp_config.json](mcp_config.json) & [.mcp.json](.mcp.json) with `<=64`-char tool names, native `${PLUGIN_ROOT}` / `${PLUGIN_DATA}` expansion, zero-dep stdlib fallbacks, and `alwaysLoad: true` |

---

## 🧪 Verification, A/B Benchmark & Clean-Room Audit

Run the hermetic 62-test verification suite, clean-room IP analyzer, and 28-task A/B benchmark self-test (zero bytecode, zero Web Hub files, 95-digest clean-room IP check, E2E Dreaming & Anti-Overfitting lifecycle, `v1.7.0` opt-in `gemini-decision-1` gates, `v1.8.0` opt-in `agy-proactive` sessions + action-only Gmail suite, and `--profile full|core` install verification):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p "test_*.py" -v
PYTHONDONTWRITEBYTECODE=1 python3 -B src/hooks/black_hat_analyzer.py --target .
PYTHONDONTWRITEBYTECODE=1 python3 -B scripts/run_ab_benchmark.py --self-test
```
