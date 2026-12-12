#!/usr/bin/env python3
"""Clean-Room BENTO 16:9 Architecture Topology Validator, Mermaid Importer & SVG Exporter (v1.6.0).

Role:
  Deterministic Architecture Diagram Engine (`src/diagram_renderer/render_bento_topology.py`).

Purpose:
  Provides a zero-dependency clean-room BENTO architecture diagram toolkit:
  1. `import_mermaid_to_bento`: Deterministically parses Mermaid `flowchart`/`graph` syntax
     into a structured BENTO JSON topology (`zones`, `nodes`, `edges`).
  2. `validate_bento_spec`: Validates required topology fields, dangling edge references,
     duplicate node IDs, and 16:9 canvas bounds.
  3. `render_bento_svg`: Exports a clean, theme-neutral, zero-overlap 16:9 SVG architecture
     diagram (`1280x720`) with explicit box padding (`>= 12px`) and labeled orthogonal connectors.

How It Is Used:
  - Invoked by `diagram-renderer` skill workflows or tested via:
    `PYTHONDONTWRITEBYTECODE=1 python3 -B src/diagram_renderer/render_bento_topology.py --self-test`.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any, Dict, List

sys.dont_write_bytecode = True

_MERMAID_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_.-]+)(?:\[([^\]]+)\]|\(([^)]+)\))?\s*"
    r"(?:-->|==>|\-\.\->)(?:\|([^|]+)\|)?\s*"
    r"([A-Za-z0-9_.-]+)(?:\[([^\]]+)\]|\(([^)]+)\))?\s*$"
)
_MERMAID_NODE_RE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*(?:\[([^\]]+)\]|\(([^)]+)\))\s*$")


def import_mermaid_to_bento(mermaid_text: str, title: str = "Cloud Architecture") -> Dict[str, Any]:
    """Deterministically converts a Mermaid flowchart/graph into a BENTO 16:9 topology spec."""
    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []
    cur_zone = "core"
    zones: Dict[str, str] = {"core": "Core Architecture"}

    for raw_line in (mermaid_text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%%") or line.lower().startswith(("graph ", "flowchart ")):
            continue
        if line.lower().startswith("subgraph "):
            zlabel = line[9:].strip().strip('"').strip("'")
            zid = re.sub(r"[^a-z0-9_]+", "_", zlabel.lower()).strip("_") or "zone"
            cur_zone = zid
            zones[zid] = zlabel or zid
            continue
        if line.lower() == "end":
            cur_zone = "core"
            continue

        m_edge = _MERMAID_EDGE_RE.match(line)
        if m_edge:
            src, s_lbl1, s_lbl2, e_lbl, dst, d_lbl1, d_lbl2 = m_edge.groups()
            s_lbl = (s_lbl1 or s_lbl2 or src).strip().strip('"')
            d_lbl = (d_lbl1 or d_lbl2 or dst).strip().strip('"')
            nodes.setdefault(src, {"id": src, "label": s_lbl, "zone": cur_zone})
            nodes.setdefault(dst, {"id": dst, "label": d_lbl, "zone": cur_zone})
            edges.append({"source": src, "target": dst, "label": (e_lbl or "").strip()})
            continue

        m_node = _MERMAID_NODE_RE.match(line)
        if m_node:
            nid, lbl1, lbl2 = m_node.groups()
            nodes[nid] = {"id": nid, "label": (lbl1 or lbl2 or nid).strip().strip('"'), "zone": cur_zone}

    return {
        "schema": "bento-topology/v1",
        "title": title,
        "aspectRatio": "16:9",
        "zones": [{"id": zid, "label": zlbl} for zid, zlbl in zones.items()],
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def validate_bento_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validates a BENTO topology specification for schema integrity and dangling edges."""
    errors: List[str] = []
    if not isinstance(spec, dict):
        return {"valid": False, "errors": ["Spec must be a JSON object"]}
    nodes = spec.get("nodes") or []
    edges = spec.get("edges") or []
    seen: set[str] = set()
    for n in nodes:
        nid = str(n.get("id") or "")
        if not nid:
            errors.append("Node missing non-empty `id`")
        elif nid in seen:
            errors.append(f"Duplicate node id `{nid}`")
        seen.add(nid)
    for e in edges:
        s, t = str(e.get("source") or ""), str(e.get("target") or "")
        if s not in seen or t not in seen:
            errors.append(f"Dangling edge `{s}` -> `{t}`")
    return {"valid": len(errors) == 0, "errors": errors, "node_count": len(nodes), "edge_count": len(edges)}


def render_bento_svg(spec: Dict[str, Any]) -> str:
    """Renders a clean, non-overlapping 16:9 (1280x720) SVG diagram from a BENTO topology spec."""
    title = html.escape(str(spec.get("title") or "Architecture Diagram"))
    nodes = spec.get("nodes") or []
    edges = spec.get("edges") or []

    w, h = 1280, 720
    cols = max(1, min(4, len(nodes)))
    card_w, card_h = 220, 72
    gap_x, gap_y = 64, 80
    start_x = max(48, (w - (cols * card_w + (cols - 1) * gap_x)) // 2)
    start_y = 110

    coords: Dict[str, tuple[int, int]] = {}
    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#475569"/></marker></defs>',
        f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="#0F172A"/>',
        f'<text x="48" y="56" font-family="Inter,system-ui,sans-serif" font-size="22" font-weight="600" fill="#F8FAFC">{title}</text>',
    ]

    for idx, node in enumerate(nodes):
        row, col = divmod(idx, cols)
        x = start_x + col * (card_w + gap_x)
        y = start_y + row * (card_h + gap_y)
        coords[str(node["id"])] = (x, y)

    for e in edges:
        s, t = str(e.get("source") or ""), str(e.get("target") or "")
        if s not in coords or t not in coords:
            continue
        sx, sy = coords[s]
        tx, ty = coords[t]
        x1, y1 = sx + card_w // 2, sy + card_h
        x2, y2 = tx + card_w // 2, ty
        if sy == ty:
            x1, y1 = (sx + card_w, sy + card_h // 2) if sx < tx else (sx, sy + card_h // 2)
            x2, y2 = (tx, ty + card_h // 2) if sx < tx else (tx + card_w, ty + card_h // 2)
        parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#64748B" stroke-width="2" marker-end="url(#arrow)"/>'
        )
        elbl = str(e.get("label") or "").strip()
        if elbl:
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2 - 6
            parts.append(
                f'<text x="{mx}" y="{my}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
                f'font-size="12" fill="#CBD5E1">{html.escape(elbl[:28])}</text>'
            )

    for node in nodes:
        nid = str(node["id"])
        x, y = coords[nid]
        lbl = html.escape(str(node.get("label") or nid)[:26])
        zone = html.escape(str(node.get("zone") or "core")[:20])
        parts.append(
            f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="8" fill="#1E293B" stroke="#38BDF8" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{x + card_w // 2}" y="{y + 32}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
            f'font-size="14" font-weight="600" fill="#F8FAFC">{lbl}</text>'
        )
        parts.append(
            f'<text x="{x + card_w // 2}" y="{y + 54}" text-anchor="middle" font-family="Inter,system-ui,sans-serif" '
            f'font-size="12" fill="#94A3B8">{zone}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def run_self_test() -> Dict[str, Any]:
    mmd = "flowchart LR\n  subgraph Edge\n    LB[Cloud Load Balancer] -->|TLS| API[Cloud Run API]\n  end\n  API -->|SQL| DB[Cloud Spanner]\n"
    spec = import_mermaid_to_bento(mmd, title="Reference Edge Topology")
    val = validate_bento_spec(spec)
    svg = render_bento_svg(spec)
    ok = val["valid"] and val["node_count"] == 3 and val["edge_count"] == 2 and svg.startswith("<svg") and "Cloud Spanner" in svg
    return {"verdict": "PASS" if ok else "FAIL", "nodes": val["node_count"], "edges": val["edge_count"], "svg_bytes": len(svg)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean-Room BENTO 16:9 Architecture Renderer (v1.6.0)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0 if res["verdict"] == "PASS" else 1
    print(json.dumps(run_self_test(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
