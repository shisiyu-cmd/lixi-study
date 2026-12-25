#!/usr/bin/env python3
"""Universal MCP stdio bridge for 理析学情 (Antigravity, Codex, Gemini CLI, Claude Code, etc.).

Zero external dependencies — uses only the Python standard library.
Forwards MCP JSON-RPC 2.0 messages over stdio to the local 理析学情 Streamable HTTP ``/mcp`` endpoint,
authenticated with a scoped, revocable ``lxag_...`` Agent Token.

Environment variables:
    LIXI_API_URL      Base URL of 理析学情 backend (default: http://127.0.0.1:8000)
    LIXI_AGENT_TOKEN  Scoped Agent token issued in 理析学情 → 设置 → Agent 优先接入中心 (lxag_...)
    LIXI_AGENT_KIND   Optional client identifier (antigravity / gemini / codex / claude_code / custom)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def forward_jsonrpc(
    base_url: str,
    token: str,
    agent_kind: str,
    payload: dict[str, Any],
    timeout: float = 60.0,
) -> dict[str, Any] | None:
    """Send a single JSON-RPC 2.0 message to ``POST <base_url>/mcp``."""
    req_id = payload.get("id")
    is_notification = "id" not in payload or req_id is None
    endpoint = base_url.rstrip("/") + "/mcp"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Lixi-Agent-Kind": agent_kind,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 202 or is_notification:
                return None
            raw = resp.read().decode("utf-8", errors="replace").strip()
            if not raw:
                return None
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        if is_notification:
            return None
        detail = ""
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw)
            detail = str(parsed.get("detail") or parsed)
        except Exception:
            detail = str(exc.reason or exc.code)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": -32001 if exc.code in (401, 403) else -32000,
                "message": f"理析学情认证或接口错误 (HTTP {exc.code}): {detail}",
            },
        }
    except urllib.error.URLError as exc:
        if is_notification:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": -32002,
                "message": f"无法连接理析学情本地服务 ({endpoint})，请先启动理析学情应用：{exc.reason}",
            },
        }
    except Exception as exc:
        if is_notification:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32603, "message": f"MCP 桥接异常：{exc}"},
        }


def run_stdio_loop(base_url: str, token: str, agent_kind: str) -> int:
    _configure_stdio_utf8()
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Invalid JSON: {exc}"},
            }
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        if not isinstance(payload, dict):
            continue
        response = forward_jsonrpc(base_url, token, agent_kind, payload)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="理析学情通用 MCP stdio 桥接服务")
    parser.add_argument("--url", default=os.environ.get("LIXI_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--token", default=os.environ.get("LIXI_AGENT_TOKEN", ""))
    parser.add_argument("--agent-kind", default=os.environ.get("LIXI_AGENT_KIND", "antigravity"))
    args = parser.parse_args()
    return run_stdio_loop(args.url, args.token.strip(), args.agent_kind.strip() or "antigravity")


if __name__ == "__main__":
    raise SystemExit(main())
