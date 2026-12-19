---
okf_version: "0.3"
title: "Open Knowledge Format (OKF v0.3) Empty Knowledge Bundle Skeleton"
description: "Empty Open Knowledge Format (OKF v0.3) root skeleton with zero pre-loaded dossiers; populated organically by user-authored Markdown concept dossiers and Nightly Dreaming consolidation."
license: Apache-2.0
---

# Open Knowledge Format (`OKF v0.3`) Empty Knowledge Bundle Skeleton

This directory ships as an **empty `OKF v0.3` skeleton** (`0` pre-loaded concept dossiers, `0` pre-loaded Knowledge Graph entities or edges) conforming to the public [Open Knowledge Format (`OKF v0.3`)](https://github.com/open-knowledge-format/open-knowledge-format) specification.

# Populating Your Own Knowledge Base

* Drop project-specific Markdown concept dossiers with a YAML frontmatter `type` under `kb/` (for example `kb/architecture/`, `kb/guides/`, or `kb/reference/`), or let the Nightly Dreaming engine consolidate verified user preferences from your own sessions.
* Run `python3 -B src/knowledge_graph/validate_okf.py --kb-root kb --strict-v03` to validate bundle conformance and `python3 -B src/knowledge_graph/okf_knowledge_compiler.py --kb-root kb` to synchronize user-created concept dossiers into `knowledge_graph.json`.
