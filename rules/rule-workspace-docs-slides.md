---
trigger: model_decision
description: >-
  Workspace Docs (3-Tab AGENT-SSOT-v1, UTF-16 emoji-safe styling, 516 pt wide-diagram width checks, external methodology omission), 16:9 4-Card Slides, 3-Row Sheets staging diffs, and BENTO/Mermaid diagrams.
---

# Workspace Docs, Slides, Sheets & Diagrams Rules (v1.6.0)

- **3-Tab AGENT-SSOT-v1 Governance**: Prefix documents `[Internal]` or `[External]`. Include `§7_REPRODUCTION_METHODOLOGY` strictly on `[Internal]` documents and omit it completely on `[External]` customer/partner deliverables (`src/mcp_google_workspace/agent_ssot_formatter.py`).
- **UTF-16 & Diagram Integrity**: Compute Google Docs styling spans in UTF-16 code units (emoji-safe), preserve inline monospace runs, protect `516.0 pt` full-width architecture diagrams from shrinking (`400–480 pt` band), and verify PNG `IHDR` aspect-ratio drift `<= 8%`.
- **BENTO & Diagrams**: Prefer deterministic Mermaid-to-BENTO conversion (`src/diagram_renderer/render_bento_topology.py`) for editable 16:9 architecture topologies, and verify Web UI / SVG widgets via `src/playwright_scraper/audit_web_ui_geometry.py`.
