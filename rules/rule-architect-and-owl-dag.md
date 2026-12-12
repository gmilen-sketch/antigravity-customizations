---
trigger: model_decision
description: >-
  Multi-source deep research (6-Block Owl DAG [SEQ-0]..[PAR-5]), 6-pillar cloud enterprise architecture, hybrid VPN/BGP validation, Stratigraph L7-to-L3 linting, and weighted Six Thinking Hats decision matrices.
---

# Architecture Scope & 6-Block Owl DAG Rules (v1.6.0)

- **6-Pillar Architecture Scope**: Cover AI/ML, Data, Application Modernization, Security, Multicloud, and Sovereign Cloud trade-offs; use weighted Six Thinking Hats decision matrices before major architectural shifts.
- **Scoped 6-Block Owl DAG**:
  - `[SEQ-0]` Execute `<= 2`-file (`< 15 KB`) or local inspections directly (`0` subagent overhead); call `ask_question` when requirements are ambiguous.
  - `[SEQ-1]` Lock matched `SKILL.md` contracts and data schemas before mutating state.
  - `[PAR-2]` Fan out concurrently only for `>= 3` remote, MCP, or `> 120 KB` sources (`MAX_DEPTH = 1`).
  - `[SEQ-3]` Reconcile cross-source conflicts and run deterministic validators (`src/autonomy_engine/cloud_calculators.py`: HA VPN/BGP/DNS, Stratigraph L7-to-L3 topology linter, Cloud Observability volume estimator).
  - `[PAR-4]` Apply `<= 4` disjoint mutations per step (`0` `.pyc` / root scratch clutter).
  - `[PAR-5]` Run unit tests, AST/clean-room checks, and readback proofs before concluding.
