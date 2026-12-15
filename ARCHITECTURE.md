# Architecture — Antigravity Customizations Suite (v1.8.0)

## 1. Design Philosophy: Pure Customizations, Zero Server Infrastructure

Unlike `antigravity-web-hub` (which bundles the self-hosted Web IDE reverse proxy, Vertex AI protocol gateway, `bootstrap.js` browser polyfill, Nginx, and Terraform), **`antigravity-customizations`** contains **strictly the portable agentic customizations** for Antigravity Core `2.38+` & CLI `1.6.0+`, Claude Code, Cursor, Windsurf, and Cloud Code.

## 2. Cross-Harness Compatibility Matrix

| Feature | Antigravity (`agy` & 2.29+) | Claude Code (`claude`) | Cursor / Windsurf / Cloud Code |
| :--- | :--- | :--- | :--- |
| **Manifest Entrypoint** | [plugin.json](plugin.json), [hooks.json](hooks.json) | [CLAUDE.md](CLAUDE.md), [.claude/settings.json](.claude/settings.json) | [AGENTS.md](AGENTS.md), [.cursorrules](.cursorrules), [.mcp.json](.mcp.json) |
| **Pre-Turn Grounding** | `PreInvocation` ([kg_pre_invocation](src/hooks/kg_pre_invocation_hook.py) `HookSystemMessage`) | `UserPromptSubmit` ([adapter](src/hooks/multi_harness_hook_adapter.py)) | MCP `query_kg` |
| **In-Progress UX Holdback** | `PostInvocation` ([ux_hook](src/hooks/black_hat_in_progress_ux_hook.py)) | [adapter](src/hooks/multi_harness_hook_adapter.py) | Native Markdown alert cards |
| **Pre-Tool Safety Gate** | `PreToolUse` ([sentinel_dispatch](src/hooks/sentinel_dispatch.py) `force_ask` + `GOLDFISH-RO-1` + Surface-2 draft check) | `PreToolUse` ([adapter](src/hooks/multi_harness_hook_adapter.py)) | MCP `verify_breakers` |
| **Post-Tool Sanity & Reduction** | `PostToolUse` ([post_edit_sanity_guard](src/hooks/post_edit_sanity_guard.py) + Surface-5 [posttool_output_reducer](src/autonomy_engine/posttool_output_reducer.py) `overwriteResult`) | `PostToolUse` (`additionalContext`) | Local test & spool logs |
| **Adversarial Stop Gate** | `Stop` ([black_hat_gate](src/hooks/agent_stop_black_hat_gate.py) `v4.21` + Surface-3 semantic rubric) | `Stop` ([adapter](src/hooks/multi_harness_hook_adapter.py)) | [Goldfish](.claude/agents/black-hat-goldfish.md) & [Judge](.claude/agents/black-hat-judge.md) |
| **20 PD-Q Skills** | [skills/](skills/) & [skills.json](skills.json) | [.claude/commands/](.claude/commands/) (`/<name>`) | `.agents/skills/<name>/SKILL.md` |
| **5 Custom Subagents** | [agents/](agents/) (`preloadSkills` + `hooks.json`) | [.claude/agents/](.claude/agents/) | `.agents/agents/<name>/agent.md` |
| **10 MCP Servers** | [mcp_config.json](mcp_config.json) (`alwaysLoad`) | [.mcp.json](.mcp.json) | [.mcp.json](.mcp.json) |

## 3. Opt-In `gemini-decision-1` Semantic Gate Layer (`v1.7.0`)

All five semantic decision surfaces use [public_decision_client.py](src/autonomy_engine/public_decision_client.py) (`POST https://generativelanguage.googleapis.com/v1beta/decisions`) strictly when `AGY_DECISION_MODE` is `hybrid` or `live` and `GEMINI_API_KEY` is set (default `off` -> zero outbound HTTP calls):

1. **Surface 1 (`PreInvocation`)**: Step-1 packed `choice` + `noul` Tier-2 skill recovery & KG entity distractor pruning (`kg_pre_invocation_hook.py`), cached per session+prompt hash (`0` calls on greetings or Steps `2..N`).
2. **Surface 2 (`PreToolUse`)**: Additive `noul` paraphrased PII, secret, or private telemetry check strictly on local external `.md`/`.txt`/`.eml`/`.html` drafts (`rule_11_anonymization.py`, `0` calls on code edits).
3. **Surface 3 (`Stop`)**: Additive `audit_semantic_stop_rubric()` catching verb-evading unverified completion claims and missing `(Breaks if: ...)` option clauses (`v421_calibration.py` + `agent_stop_black_hat_gate.py`), never weakening deterministic `C1..C15c` gates.
4. **Surface 4 (`PreInvocation` JIT Relay)**: Coalesced CLI error-recovery priority scoring (`context_handoff_and_jit.py`).
5. **Surface 5 (`PostToolUse`)**: Hybrid Anchor-Pinned + Lossless-Spool output reducer (`posttool_output_reducer.py`) pinning Head/Tail/Error/Traceback/diff/exit anchors, packing `<=48` middle chunks into 1 call, spooling `100%` raw output to `<cache_dir>/posttool_spool/`, and strictly excluding file read/edit tools and Goldfish/Judge/Critic verification subagents.

## 4. Opt-In Proactive Inbox Plugin (`plugins/agy-proactive/`, `v1.8.0`)

Shipped as a self-contained opt-in modular pack (`disabled: true` by default in [plugins/agy-proactive/plugin.json](plugins/agy-proactive/plugin.json)) with zero repository scanning and an opt-in Gmail connector (`gmailConnectorEnabled: false` by default):

1. **Observational Session Completeness Auditor (`Stop`)**: [proactive_session_auditor.py](src/hooks/proactive_session_auditor.py) runs via `run_hook_safe.sh stop_open` (strictly non-blocking `{"decision": "allow"}`), detecting unresolved failing commands, unverified code edits, unresolved stub markers in edited files (bounded read), and deferred-work caveats, writing atomic JSONL records to `${PLUGIN_DATA}/proactive/session_audits.jsonl`.
2. **Action-Only Editorial Gate**: [proactive_editorial_gate.py](src/autonomy_engine/proactive_editorial_gate.py) drops informational/FYI/digest/receipt/thank-you emails, extracts `actionType`/`actionSummary`/`deadlineHint`, enforces 4-hour presence idle sleep and 7-day auto-pause, auto-retires resolved sessions and replied Gmail threads, and optionally packs `gemini-decision-1` `noul` + `choice` refinement.
3. **Fail-Closed Background Guard & Control Plane**: [proactive_guard.py](src/hooks/proactive_guard.py) blocks `gmail_send_email`, shell, browser, and `preferences.md` writes on `proactive_bg` turns while permitting reversible `gmail_draft` / `gmail_thread` ([index.js](src/mcp_google_workspace/index.js)); [proactive_ctl_mcp.py](src/mcp_servers/proactive_ctl_mcp.py) and the sandboxed Node.js `SIDEBAR` + `AUX_PANE` sidecar ([main.mjs](plugins/agy-proactive/sidecars/proactive-engine/main.mjs)) provide live triage, SSE updates, and `proactive-chat` steering.
