#!/usr/bin/env python3
"""DeepSeek Harness / OpenAI-compatible Agent Loop integration example for 理析学情.

Demonstrates pulling standard function-calling tool definitions from
``GET /api/v1/agent-bridge/tools-schema`` and dispatching tool calls straight to
``POST /mcp`` using a scoped ``lxag_...`` Agent token.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any


LIXI_API_URL = os.environ.get("LIXI_API_URL", "http://127.0.0.1:8000").rstrip("/")
LIXI_AGENT_TOKEN = os.environ.get("LIXI_AGENT_TOKEN", "")


def fetch_lixi_tools() -> list[dict[str, Any]]:
    """Fetch OpenAI / DeepSeek compatible function-calling tools schema."""
    req = urllib.request.Request(f"{LIXI_API_URL}/api/v1/agent-bridge/tools-schema")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))["tools"]


def call_lixi_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute one 理析学情 tool via Streamable HTTP /mcp with scoped Agent Bearer token."""
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }
    req = urllib.request.Request(
        f"{LIXI_API_URL}/mcp",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LIXI_AGENT_TOKEN}",
            "X-Lixi-Agent-Kind": "deepseek_harness",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


if __name__ == "__main__":
    tools = fetch_lixi_tools()
    print(f"Loaded {len(tools)} tools for DeepSeek Harness:")
    for t in tools:
        print(" -", t["function"]["name"])
    if LIXI_AGENT_TOKEN:
        print("Pending jobs:", json.dumps(call_lixi_tool("lixi_list_jobs", {"status": "pending"}), ensure_ascii=False, indent=2))
    else:
        print("Set LIXI_AGENT_TOKEN=lxag_... to test live tool calls.")
