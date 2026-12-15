# Antigravity Customizations Suite — Script, Hook, Sidecar & MCP Workflow Directory (`v1.8.0`)

## 1. Lifecycle Hooks, Benchmark Runner & Security Gate (`hooks.json`, `src/hooks/` & `scripts/`)
| Hook / Script Module | Event / Mode Binding | Purpose |
| :--- | :--- | :--- |
| [**run_hook_safe.sh**](src/hooks/run_hook_safe.sh) | All Hook Events | Fail-open POSIX `/bin/sh` wrapper enforcing `PYTHONDONTWRITEBYTECODE=1`, `PYTHONSAFEPATH=1`, multi-path lookup, and `{}` vs `{"decision":"allow"}` fail-open. |
| [**execution_mode_router.py**](src/hooks/execution_mode_router.py) | `PreInvocation`, `Stop` | Classifies SWE/benchmark sandbox turns vs. enterprise domain turns and strips Turn-0 metadata/system blocks. |
| [**lazy_plugin_bootstrap.py**](src/hooks/lazy_plugin_bootstrap.py) | `PreInvocation` & CLI | `< 1 ms` warm check; initializes empty Knowledge Graph skeleton, backs up prior customizations (`--backup-existing`), and merges legacy configs (`--merge-legacy`). |
| [**multi_harness_hook_adapter.py**](src/hooks/multi_harness_hook_adapter.py) | All Hook Events | Bridges Antigravity (`PreInvocation`, `PostInvocation`, `PreToolUse`, `Stop`) and Claude Code (`UserPromptSubmit`, `PreToolUse`, `Stop`) hook payloads. |
| [**kg_pre_invocation_hook.py**](src/hooks/kg_pre_invocation_hook.py) | `PreInvocation` | Emits strict `HookSystemMessage`, `/dev/shm` turn-hook cache, Dual-Mode SWE classifier, `KG-N5` negation filter, and `okf:*` dossier grounding. |
| [**black_hat_in_progress_ux_hook.py**](src/hooks/black_hat_in_progress_ux_hook.py) | `PostInvocation` | Injects zero-token `[!WARNING]` UI verification banner, holds back `<artifact>.metadata.json` `userFacing` cards until Judge `APPROVED`, and rewrites subagent `Role` prefixes. |
| [**sentinel_dispatch.py**](src/hooks/sentinel_dispatch.py) | `PreToolUse` | Enforces `force_ask` destructive/control-plane mediation, `GOLDFISH-RO-1` read-only subagent command guard, `L3` identical-command anti-spin, and retired model blocks. |
| [**agent_stop_black_hat_gate.py**](src/hooks/agent_stop_black_hat_gate.py) | `Stop` | Enforces `v4.18` Adaptive `K=1..3` `[SHARD:<id>]` Multi-Goldfish -> Holistic Judge (`C6-Multi`/`C6-Holistic`) gate, `C3b` transcript mutation check, and `Case R` reactive unlock. |
| [**black_hat_analyzer.py**](src/hooks/black_hat_analyzer.py) | CLI / Pre-Commit | Static AST, JSON, silent-fallback, UTF-8/binary extension, corporate token, and 95-digest SHA-256 clean-room IP verifier (`--target <dir>`). |
| [**stdio_fastmcp_compat.py**](src/mcp_servers/stdio_fastmcp_compat.py) | All Python MCPs | Zero-dependency stdlib MCP JSON-RPC 2.0 `stdio` compatibility server when `fastmcp` is not pre-installed on customer machines. |
| [**run_ab_benchmark.py**](scripts/run_ab_benchmark.py) | `--self-test` / CLI | Turnkey 28-task Paired Harness A/B Benchmark Orchestrator (`--mode dual-daemon` & `--mode harbor`) with Wilcoxon/McNemar statistics. |
| [**test_customizations_suite.py**](tests/test_customizations_suite.py) | Unittest Suite | Hermetic clean-room suite across [test_customizations_suite.py](tests/test_customizations_suite.py), [test_v140_wave12_and_hooks.py](tests/test_v140_wave12_and_hooks.py), and [test_v150_v390_sync_and_ip_audit.py](tests/test_v150_v390_sync_and_ip_audit.py). |

## 2. Sidecars (`sidecars.json` & `sidecars/`)
| Sidecar | Runtime Mode | Description |
| :--- | :--- | :--- |
| [**autonomy-dashboard**](sidecars/autonomy-dashboard/sidecar.json) | AuxPane Web UI | Interactive AuxPane UI (`server.py` / `main.mjs`) with `/preload.js` bridge, 17 CSS theme tokens, and live `/api/status` telemetry. |
| [**kg_cdc_watcher**](sidecars/kg_cdc_watcher/sidecar.json) | Background Daemon | Streams real-time file modification events (`watcher.py`) into Bitemporal Knowledge Graph memory. |
| [**daily-nightly-dreaming-engine**](sidecars/daily-nightly-dreaming-engine/sidecar.json) | Scheduled Cron | Runs nightly (`30 0 * * *`) ACT-R power-law decay, 7-day patch TTL checks, 8-Mutant Saboteur anti-overfitting gate, and KG consolidation. |

## 3. Eager-Loaded MCP Servers (`10` Servers in `mcp_config.json` & `.mcp.json`)
| MCP Server | Entrypoint | Transport & Loading |
| :--- | :--- | :--- |
| `autonomy_engine` | [mcp_autonomy_hub.py](src/autonomy_engine/mcp_autonomy_hub.py) | Stdio (`alwaysLoad: true`) |
| `knowledge_graph` | [kg_mcp_server.py](src/knowledge_graph/kg_mcp_server.py) | Stdio (`alwaysLoad: true`) |
| `diagram_renderer` | [diagram_mcp_server.py](src/diagram_renderer/diagram_mcp_server.py) | Stdio (`alwaysLoad: true`) |
| `six_hats_evaluator` | [six_hats_mcp_server.py](src/six_hats_evaluator/six_hats_mcp_server.py) | Stdio (`alwaysLoad: true`) |
| `playwright_scraper` | [playwright_mcp_server.py](src/playwright_scraper/playwright_mcp_server.py) | Stdio (`alwaysLoad: true`) |
| `deep_research` | [mcp_deep_research.py](src/mcp_deep_research.py) | Stdio (`alwaysLoad: true`) |
| `google_workspace` | [index.js](src/mcp_google_workspace/index.js) | Node Stdio (`alwaysLoad: true`) |
| `browser_cdp` | [browser_cdp_mcp.py](src/mcp_servers/browser_cdp_mcp.py) | Stdio (`alwaysLoad: true`) |
| `cloud_telemetry` | [cloud_telemetry_mcp.py](src/mcp_servers/cloud_telemetry_mcp.py) | Stdio (`alwaysLoad: true`) |
| `workspace_docs` | [workspace_docs_mcp.py](src/mcp_servers/workspace_docs_mcp.py) | Stdio (`alwaysLoad: true`) |

## v1.6.0 Clean-Room Runtime, Surfacing & Domain Additions

| Script | Role & Purpose |
| :--- | :--- |
| `src/utils/runtime_paths.py` | Portable container/workstation cache & `${PLUGIN_DATA}` path resolver |
| `src/hooks/stop_gate_lib/v421_calibration.py` | Stop-Gate v4.19–v4.21 risk tiers, `C11`, `C12e`, `C15c`, `OPT-1`/`OPT-4` |
| `src/hooks/post_edit_sanity_guard.py` | `<3ms` `PostToolUse` Python syntax, `typing`, AST-delta & LOC advisory guard |
| `src/hooks/context_handoff_and_jit.py` | `#T5e` context pressure, `IMP-01`/`IMP-02`/`IMP-07` guards & Mid-Turn JIT relay |
| `src/autonomy_engine/adaptive_surfacing_engine.py` | Pure-stdlib Empirical-Bayes 5-axis Day-0 adaptive output surfacing engine |
| `src/autonomy_engine/cloud_calculators.py` | Clean-room HA VPN/BGP, Stratigraph L7–L3, Cloud Observability & 10-K ratio calculators |
| `src/diagram_renderer/render_bento_topology.py` | Deterministic Mermaid-to-BENTO importer, validator & 16:9 SVG exporter |

## v1.7.0 Opt-In Gemini Decision Gates & Surface-5 Output Reducer

| Script | Role & Purpose |
| :--- | :--- |
| [public_decision_client.py](src/autonomy_engine/public_decision_client.py) | Pure-stdlib `POST /v1beta/decisions` (`gemini-decision-1`) client with `noul`/`choice`/`score` packing, SHA-256 disk cache, `30s` fail-open breaker, offline route guard & optional `gemini-3.5-flash-lite` fallback (`AGY_DECISION_MODE=off` default) |
| [posttool_output_reducer.py](src/autonomy_engine/posttool_output_reducer.py) | Surface-5 Hybrid Anchor-Pinned + Lossless-Spool `PostToolUse` reducer (`>=4096` B, `<=48` chunks in 1 call, strict read/edit & Goldfish/Judge/Critic exclusions, `<cache_dir>/posttool_spool/`) |
| [test_v170_public_decision_gates.py](tests/test_v170_public_decision_gates.py) | Hermetic local `http.server` mock regression suite verifying `public_decision_client.py`, Surfaces 1–5, and `r31`/`v421` security wiring |

## v1.8.0 Opt-In Session Completeness + Action-Only Gmail Proactive Inbox (`plugins/agy-proactive/`)

| Script | Role & Purpose |
| :--- | :--- |
| [proactive_session_auditor.py](src/hooks/proactive_session_auditor.py) | Observational `Stop` hook (strictly `{"decision": "allow"}`, wired via `run_hook_safe.sh stop_open`) detecting failing commands, unverified code edits, unresolved stubs (`TODO`/`FIXME`/`NotImplementedError`/`TBD`), and deferred-work caveats, writing atomic JSONL audits to `${PLUGIN_DATA}/proactive/session_audits.jsonl` |
| [proactive_editorial_gate.py](src/autonomy_engine/proactive_editorial_gate.py) | Session completeness + opt-in action-only Gmail (`gmail_connector_enabled=False` default) delta fingerprinting, 4h presence idle sleep, informational email dropping, `actionType`/`actionSummary`/`deadlineHint` extraction, auto-retire on `complete: true`/sent threads, and packed `gemini-decision-1` `noul` + `choice` gating |
| [proactive_guard.py](src/hooks/proactive_guard.py) | Fail-closed `PreToolUse` command hook on `proactive_bg` turns: blocks `gmail_send_email`, shell, browser, and `preferences.md` writes while allowing reversible `gmail_draft` |
| [proactive_ctl_mcp.py](src/mcp_servers/proactive_ctl_mcp.py) | Stdio FastMCP control server (`proactive_status`, `proactive_list`, `proactive_settings`, `proactive_triage`, `proactive_prefs`) for CLI, Claude Code, and `proactive-chat` steering |
| [main.mjs](plugins/agy-proactive/sidecars/proactive-engine/main.mjs) | Zero-dependency Node.js `SIDEBAR` + `AUX_PANE` Proactive Inbox sidecar monitoring internal session audits (`session_audits.jsonl` + `product.v1.ConversationService`) and opt-in action-only Gmail REST with reversible `users.drafts.create` staging |
| [test_agy_proactive_sessions_gmail.py](tests/test_agy_proactive_sessions_gmail.py) | Hermetic unit & loopback E2E verification suite for `plugins/agy-proactive/`, `proactive_session_auditor.py`, opt-in action-only Gmail classification, safety guard, and `install.sh` materialization |
