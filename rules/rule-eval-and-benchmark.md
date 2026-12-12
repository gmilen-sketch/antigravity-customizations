---
trigger: model_decision
description: >-
  Paired A/B harness benchmarking (run_ab_benchmark.py), Gate G15 reference/null calibration, failed-run transcript retention, anti-overfitting saboteur sweeps, and clean-room IP audits.
---

# Evaluation, Benchmarking & Clean-Room Release Rules (v1.6.0)

- **Ceteris-Paribus A/B Benchmarking**: Use identical model tiers, temperature `0.0`, isolated `HOME`/`XDG` directories, calibrated wall-clock timeout caps, and failed-run transcript retention (`scripts/run_ab_benchmark.py`).
- **Anti-Overfitting & Clean-Room Gates**: Require `100%` Saboteur mutant kill rate (`src/autonomy_engine/anti_overfitting_gate.py`), `0` findings in `src/hooks/black_hat_analyzer.py`, `0` `.pyc` files, empty Knowledge Graph skeleton (`0` pre-loaded entities/nodes/edges), and `<= 64`-character MCP tool names across all plugins.
- **Modular LOC Ratchet**: Keep core Python modules concise (`< 2,500` LOC) by extracting cohesive sibling `*_lib` subpackages.
