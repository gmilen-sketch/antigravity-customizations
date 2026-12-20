# Copy-Paste Agent Deployment Prompts (`v1.8.1`)

Copy and paste any of the prompts below directly into **Antigravity 2.0 IDE**, **Antigravity Web Hub**, **Antigravity CLI (`agy`)**, **Claude Code (`claude`)**, **Cursor**, **Windsurf**, or **Google Cloud Code**. Your agent will autonomously back up any pre-existing user customizations, clone and install all 7 customization primitives, run the full clean-room verification suite, review how your backed-up customizations can be integrated alongside the deployed suite, and output a 3-column readiness scorecard.

---

## 🚀 Prompt 1: Full Zero-Touch Deployment, Pre-Existing Backup & Integration Review (Recommended)

Paste this prompt into a fresh or existing agent session to deploy the complete **Antigravity Customizations Suite (`v1.8.1`)** while safely backing up and reviewing any prior customizations:

```text
Deploy and verify the Antigravity Customizations Suite (v1.8.1) in this environment,
safely backing up and reviewing any pre-existing user customizations, by executing
these exact steps without interactive prompts:

1. Clone or update the clean-room repository into ~/antigravity-customizations:
   if [ -d "$HOME/antigravity-customizations/.git" ]; then
     git -C "$HOME/antigravity-customizations" fetch --depth 1 origin main && \
       git -C "$HOME/antigravity-customizations" reset --hard origin/main
   else
     rm -rf "$HOME/antigravity-customizations"
     git clone --depth 1 \
       https://github.com/gmilen-sketch/antigravity-customizations.git \
       "$HOME/antigravity-customizations"
   fi

2. Back up any pre-existing user customizations (rules, skills, subagents,
   hooks.json, mcp_config.json, CLAUDE.md, .cursorrules) into
   `~/.gemini/antigravity/plugin_data/antigravity-customizations/`
   (`legacy_standalone_backup/`) before installing:
   python3 -B "$HOME/antigravity-customizations/src/hooks/lazy_plugin_bootstrap.py" \
     --backup-existing --home "$HOME"

3. Install the Unified Plugin, 5 Modular Packs (4 core domain packs:
   agy-core-governance, agy-knowledge-graph, agy-cloud-architect,
   agy-workspace-automation + opt-in agy-proactive), Role Bundle,
   Bitemporal Knowledge Graph, 20 PD-Q Skills, 5 Subagents, 6 Rules
   (3 always-on + 3 conditional), 6 ParseHooks Lifecycle Hooks, 10 Eager MCP
   Servers, and 3 Zero-Permission Sidecars, and run the built-in 7-primitive +
   unit-test verifier:
   cd "$HOME/antigravity-customizations" && ./scripts/install.sh --target all --verify

4. If the native `agy` CLI is available on PATH, also register the root plugin via:
   command -v agy >/dev/null 2>&1 && \
     agy plugin install "$HOME/antigravity-customizations" || true

5. If an Antigravity 2.0 / Web Hub Language Server is listening locally on port 8080
   or 8081, probe `/exa.language_server_pb.LanguageServerService/GetAllSkills`,
   `GetAllCustomAgentConfigs`, and `GetMcpServerStates` to confirm live registration.

6. Review `LEGACY_CUSTOMIZATIONS_REVIEW.md` (and `legacy_customizations_review.json`)
   in `~/.gemini/antigravity/plugin_data/antigravity-customizations/`:
   - If pre-existing customizations were found (`discovered_count > 0`), list every
     backed-up rule, skill, subagent, hook, and MCP server, explain which items
     coexist automatically (`AUTO_COEXISTING`) vs. which are ready to merge
     (`BACKED_UP_FOR_MERGE`), and offer to run:
     python3 -B "$HOME/antigravity-customizations/src/hooks/lazy_plugin_bootstrap.py" \
       --merge-legacy --home "$HOME"
     to non-destructively integrate custom rules (`legacy-user-customizations.md`),
     custom hooks, and custom MCP servers alongside the v1.8.1 suite.

7. Report a 3-column Markdown table (`Target | Behavior & Outcome | Status`)
   confirming all 7 customization primitives, pre-existing customization backup
   and integration status, and that the unit test suite passed with exit code 0.
```

---

## 🔄 Prompt 2: One-Step Integration of Backed-Up User Customizations (`--merge-legacy`)

If **Prompt 1** detected pre-existing customizations in `LEGACY_CUSTOMIZATIONS_REVIEW.md` (`discovered_count > 0`), paste this prompt to automatically merge them alongside the deployed `v1.8.1` suite without overwriting any of the 7 core primitives:

```text
Run:
  python3 -B "$HOME/antigravity-customizations/src/hooks/lazy_plugin_bootstrap.py" \
    --merge-legacy --home "$HOME"
to integrate my backed-up custom rules into
`~/.gemini/config/rules/legacy-user-customizations.md`, merge my custom top-level
hooks into `~/.gemini/config/hooks.json`, and merge my custom `mcpServers` entries
into `~/.gemini/config/mcp_config.json`, then verify with:
  cd "$HOME/antigravity-customizations" && ./scripts/install.sh --target all --verify
```

---

## 🧩 Prompt 3: Selective Modular Domain Pack Deployment (Antigravity 2.0 UI / CLI)

Paste this prompt if you want to install the suite for **Antigravity 2.0 / `agy` CLI only** and selectively toggle the 4 core modular domain packs (`agy-core-governance`, `agy-knowledge-graph`, `agy-cloud-architect`, `agy-workspace-automation`; plus opt-in `agy-proactive` as the 5th pack):

```text
Clone https://github.com/gmilen-sketch/antigravity-customizations.git into
~/antigravity-customizations, run
`./scripts/install.sh --target agy --plugin-only --verify`,
inspect `LEGACY_CUSTOMIZATIONS_REVIEW.md` under
`~/.gemini/antigravity/plugin_data/antigravity-customizations/` for any backed-up
user customizations, and list the installed plugin directories under
`~/.gemini/config/plugins/` (`antigravity-customizations` plus the 4 core domain
packs, and optional `agy-proactive` if enabled) in a 3-column status table.
```

---

## 🧹 Prompt 4: Clean-Slate Rollback & Uninstall Prompt

Paste this prompt to cleanly remove all installed customizations and restore any backed-up user rules:

```text
Run `"$HOME/antigravity-customizations/scripts/uninstall.sh"` to remove the
Antigravity Customizations Suite, restore any backed-up standalone rules in
`~/.gemini/config/rules/`, and verify that
`~/.gemini/config/plugins/antigravity-customizations` has been cleanly removed.
```

---

## 📊 Expected Verification Output Scorecard

When **Prompt 1** completes, your agent will output a verification summary matching this baseline:

| Target | Behavior & Outcome | Status |
| :--- | :--- | :--- |
| **Legacy Backup & Review** | Prior rules, skills, subagents, hooks, and MCPs backed up & reviewed in `LEGACY_CUSTOMIZATIONS_REVIEW.md` | ✅ |
| [**plugin.json**](plugin.json) & [**plugins/**](plugins/) | Root `v1.8.1` plugin, `enterprise_architect` bundle, and 5 modular packs (4 domain + opt-in `agy-proactive`) installed | ✅ |
| [**knowledge_graph.seed.json**](resources/knowledge_graph.seed.json) | Empty Bitemporal Knowledge Graph (`OKF v0.3`) skeleton initialized (`0` pre-loaded nodes, `0` edges, `< 1 ms` warm cache) | ✅ |
| [**skills.json**](skills.json) (`20` Skills) | `7` Tier-1 always-on skills (`-58%` token drop) + `13` Tier-2 dynamic skills active | ✅ |
| [**agents.json**](agents.json) (`5` Subagents) | Goldfish, Judge, Critic, Dreaming Reasoner, and Workspace Housekeeper subagents ready | ✅ |
| [**rules.json**](rules.json) (`6` Rules) | `3` always-on ([GEMINI.md](rules/GEMINI.md), [AGENTS.md](rules/AGENTS.md), [no-bullshit.md](rules/no-bullshit.md), `< 7 KB` budget) + `3` conditional rules active | ✅ |
| [**hooks.json**](hooks.json) (`6` Lifecycle Hooks) | `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`, and `SessionStart` (`sentinel`, `kg-grounding`, `output-reducer`, `black-hat-gate`) active | ✅ |
| [**mcp_config.json**](mcp_config.json) & [**sidecars.json**](sidecars.json) | `10` Eager MCP servers (`alwaysLoad: true`) + `3` zero-permission sidecars ready | ✅ |
| [**test_customizations_suite.py**](tests/test_customizations_suite.py) | All `73/73` clean-room, Wave-12, Dreaming, plugin, `v1.7.0` decision-gate, and `v1.8.1` proactive tests pass | ✅ |
