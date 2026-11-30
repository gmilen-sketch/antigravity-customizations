#!/usr/bin/env python3
import os
import sys
import json

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
for _p in (_HERE, _SRC):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mcp_servers.stdio_fastmcp_compat import FastMCP
from kg_engine import get_kg_engine

EAGER_TOOL_META = {"antigravity/alwaysLoad": True}

mcp = FastMCP("knowledge_graph")

@mcp.tool()
def search_entities(query: str, limit: int = 10) -> str:
    """Search for entities or concepts stored in the long-term knowledge graph memory."""
    engine = get_kg_engine()
    results = engine.search_nodes(query, limit=limit)
    return json.dumps(results, indent=2)

@mcp.tool()
def get_subgraph(target_id: str, max_hops: int = 2) -> str:
    """Retrieve an ultra-compact prompt-ready context block for a target entity or concept."""
    engine = get_kg_engine()
    return engine.get_subgraph_context(target_id, max_hops=max_hops)

@mcp.tool()
def kg_upsert_node(node_id: str, label: str, node_type: str = "entity", description: str = "") -> str:
    """Upsert a new entity, insight, or learning into long-term graph memory."""
    engine = get_kg_engine()
    node = engine.upsert_node(node_id, label, node_type, description)
    return f"Successfully saved entity '{label}' ({node_id}) to knowledge graph."

@mcp.tool()
def kg_upsert_edge(source: str, target: str, relation: str = "relates_to", weight: float = 1.0) -> str:
    """Create a directional relationship/edge between two memory nodes."""
    engine = get_kg_engine()
    edge = engine.upsert_edge(source, target, relation, weight)
    return f"Successfully linked '{source}' --({relation})--> '{target}'."


# Backward-compatible Python aliases for internal callers
kg_search_entities = search_entities
kg_get_subgraph_context = get_subgraph

if __name__ == "__main__":
    mcp.run(transport="stdio")
