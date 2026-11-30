#!/usr/bin/env python3
"""
FastMCP Server for Diagram Rendering v15.2 in Antigravity Web Hub.
Exposes tools for compiling Mermaid and GCP Draw text diagrams into BENTO PNG/SVG image artifacts.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
for _p in (_HERE, _SRC):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mcp_servers.stdio_fastmcp_compat import FastMCP

from render_mermaid import render_mermaid_to_png, compile_markdown_diagrams
from render_gcp_draw import render_gcp_draw_to_svg

EAGER_TOOL_META = {"antigravity/alwaysLoad": True}

mcp = FastMCP("diagram_renderer_mcp")


@mcp.tool()
def render_diagram(mermaid_code: str, output_path: str = "/tmp/diagram.png") -> str:
    """Compiles a raw Mermaid code block into a PNG or SVG image artifact."""
    result_path = render_mermaid_to_png(mermaid_code, output_path)
    return f"Successfully compiled diagram artifact to: {result_path}"


@mcp.tool()
def render_gcp_arch(gcpdraw_code: str, output_path: str = "/tmp/gcp-architecture.svg") -> str:
    """Compiles a GCP Draw DSL specification into a BENTO SVG architecture diagram."""
    result_path = render_gcp_draw_to_svg(gcpdraw_code, output_path)
    return f"Successfully compiled GCP architecture diagram to: {result_path}"


@mcp.tool()
def render_md_diags(markdown_content: str, output_dir: str = "/tmp/diagrams") -> str:
    """Scans markdown content for ```mermaid ... ``` code blocks and replaces them with compiled PNG image references."""
    return compile_markdown_diagrams(markdown_content, output_dir=output_dir)


# Backward-compatible Python aliases for internal callers
render_gcp_architecture = render_gcp_arch
process_markdown_diagrams = render_md_diags


if __name__ == "__main__":
    mcp.run()
