#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AstrBot MCP Server
Provides tool interfaces for AstrBot plugin development.

This server reads documentation from the skill-astrbot-dev references directory,
which is part of the AstrBot-Skill repository. Configure the path in config.yaml.
"""

import json
import os
import asyncio
from typing import Any, Dict, List, Optional
from mcp.server import Server
from mcp.types import Tool, TextContent

# Resolve paths relative to this script's directory
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# MCP server instance
app = Server("astrbot-mcp")

# Load configuration
def load_config() -> dict:
    """Load config.yaml from the same directory as this script."""
    import yaml
    config_path = os.path.join(SCRIPT_DIR, "config.yaml")
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

CONFIG = load_config()

# Resolve references base path
def get_references_base_path() -> str:
    """Resolve the base path for documentation references."""
    # From config
    config_path = CONFIG.get("docs", {}).get("base_path", "")
    if config_path:
        if os.path.isabs(config_path):
            return config_path
        # Resolve relative to config file location (same dir as server.py)
        resolved = os.path.normpath(os.path.join(SCRIPT_DIR, config_path))
        return resolved

    # Default: look for AstrBot-Skill repo alongside this repo
    default_path = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "AstrBot-Skill", "skill-astrbot-dev", "references"))
    return default_path

REFERENCES_BASE_PATH = get_references_base_path()

# Document index (auto-discovered from references directory)
def discover_docs_index(base_path: str) -> Dict[str, Dict[str, str]]:
    """Auto-discover available documentation by scanning the references directory."""
    index = {}
    if not os.path.exists(base_path):
        return index

    for category in os.listdir(base_path):
        cat_path = os.path.join(base_path, category)
        if not os.path.isdir(cat_path):
            continue

        docs = {}
        for filename in sorted(os.listdir(cat_path)):
            if not filename.endswith(".md"):
                continue
            doc_name = filename[:-3]
            # Extract description from frontmatter or first heading
            filepath = os.path.join(cat_path, filename)
            description = f"{category}/{doc_name}"
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("# "):
                            description = line[2:].strip()
                            break
                        elif line == "---":
                            continue
                        elif not line:
                            continue
                        else:
                            break
            except Exception:
                pass
            docs[doc_name] = description

        if docs:
            index[category] = docs

    return index

DOCS_INDEX = discover_docs_index(REFERENCES_BASE_PATH)


@app.list_tools()
async def list_tools() -> List[Tool]:
    """List all available tools."""
    categories = sorted(DOCS_INDEX.keys())
    return [
        Tool(
            name="get_doc",
            description="Fetch AstrBot development document content",
            inputSchema={
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": categories,
                        "description": "Document category",
                    },
                    "doc_name": {
                        "type": "string",
                        "description": "Document name (without .md suffix)",
                    },
                },
                "required": ["category", "doc_name"],
            },
        ),
        Tool(
            name="list_docs",
            description="List all available documents",
            inputSchema={
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": categories,
                        "description": "Document category (optional; lists all if omitted)",
                    }
                },
            },
        ),
        Tool(
            name="search_docs",
            description="Search document content by keyword",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search keyword",
                    }
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_hook_inventory",
            description="Get the complete hook inventory",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
    """Dispatch tool calls."""
    if name == "get_doc":
        return await get_doc(arguments["category"], arguments["doc_name"])
    elif name == "list_docs":
        category = arguments.get("category")
        return await list_all_docs(category)
    elif name == "search_docs":
        return await search_docs(arguments["query"])
    elif name == "get_hook_inventory":
        return await get_hook_inventory()
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def get_doc(category: str, doc_name: str) -> List[TextContent]:
    """Fetch a specific document."""
    file_path = os.path.join(REFERENCES_BASE_PATH, category, f"{doc_name}.md")

    if not os.path.exists(file_path):
        available = ""
        if category in DOCS_INDEX:
            available = f" Available docs in '{category}': {', '.join(DOCS_INDEX[category].keys())}"
        return [
            TextContent(
                type="text", text=f"Document not found: {category}/{doc_name}.md{available}"
            )
        ]

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    return [TextContent(type="text", text=content)]


async def list_all_docs(category: Optional[str] = None) -> List[TextContent]:
    """List all available documents, optionally filtered by category."""
    if category:
        if category not in DOCS_INDEX:
            available = ", ".join(DOCS_INDEX.keys())
            return [TextContent(type="text", text=f"Unknown category: {category}. Available: {available}")]

        docs = DOCS_INDEX[category]
        result = f"## {category}\n\n"
        for doc_id, desc in docs.items():
            result += f"- `{doc_id}`: {desc}\n"

        return [TextContent(type="text", text=result)]
    else:
        result = "# AstrBot Development Docs Index\n\n"
        result += f"References path: `{REFERENCES_BASE_PATH}`\n\n"
        for cat, docs in DOCS_INDEX.items():
            result += f"## {cat}\n\n"
            for doc_id, desc in docs.items():
                result += f"- `{doc_id}`: {desc}\n"
            result += "\n"

        return [TextContent(type="text", text=result)]


async def search_docs(query: str) -> List[TextContent]:
    """Search documents for a keyword and return matching context."""
    results = []

    for category in DOCS_INDEX.keys():
        cat_path = os.path.join(REFERENCES_BASE_PATH, category)
        if not os.path.exists(cat_path):
            continue

        for filename in os.listdir(cat_path):
            if not filename.endswith(".md"):
                continue

            file_path = os.path.join(cat_path, filename)
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            if query.lower() in content.lower():
                lines = content.split("\n")
                matched_lines = []
                for i, line in enumerate(lines):
                    if query.lower() in line.lower():
                        start = max(0, i - 2)
                        end = min(len(lines), i + 3)
                        matched_lines.extend(lines[start:end])
                        matched_lines.append("---")

                if matched_lines:
                    doc_name = filename[:-3]
                    results.append(
                        f"### {category}/{doc_name}\n"
                        + "\n".join(matched_lines[:20])
                    )

    if not results:
        return [
            TextContent(
                type="text", text=f"No documents found matching '{query}'"
            )
        ]

    return [TextContent(type="text", text="\n\n".join(results[:5]))]


async def get_hook_inventory() -> List[TextContent]:
    """Return the pre-generated hook inventory."""
    # Check config for hook inventory path
    hook_output_path = CONFIG.get("hooks", {}).get("output_path", "")
    if hook_output_path:
        if not os.path.isabs(hook_output_path):
            hook_output_path = os.path.normpath(os.path.join(SCRIPT_DIR, hook_output_path))
    else:
        hook_output_path = os.path.normpath(
            os.path.join(REFERENCES_BASE_PATH, "..", ".tmp", "hook_inventory")
        )

    if os.path.exists(hook_output_path):
        result = "# AstrBot Hook Inventory\n\n"
        for filename in sorted(os.listdir(hook_output_path)):
            if filename.endswith(".md"):
                with open(
                    os.path.join(hook_output_path, filename), "r", encoding="utf-8"
                ) as f:
                    result += f.read() + "\n\n"
        return [TextContent(type="text", text=result)]
    else:
        generator_script = CONFIG.get("hooks", {}).get("generator_script", "")
        return [
            TextContent(
                type="text",
                text=f"Hook inventory not generated. Path checked: `{hook_output_path}`.\n"
                     f"Run the generator script to create it: `{generator_script}`",
            )
        ]


async def main():
    """Entry point."""
    from mcp.server.stdio import stdio_server

    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream, write_stream, app.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
