#!/usr/bin/env python3
"""Universal MCP stdio bridge for 理析学情 (Antigravity, Codex, Gemini CLI, Claude Code/Desktop, etc.).

Zero external dependencies — uses only the Python standard library.
Forwards MCP JSON-RPC 2.0 messages over stdio to the local 理析学情 Streamable HTTP ``/mcp`` endpoint,
authenticated with a scoped, revocable ``lxag_...`` Agent Token.

Supports automatic port discovery for the Windows/macOS desktop app via ``desktop-runtime.json``:
- Set ``LIXI_API_URL=auto`` (or leave unset) to always follow the running desktop app's active port.
- Even when ``LIXI_API_URL`` points to a previously saved localhost port, connection refusal automatically
  falls back to the currently running desktop app's loopback port.

Environment variables:
    LIXI_API_URL       Base URL of 理析学情 backend or "auto" (default: auto)
    LIXI_AGENT_TOKEN   Scoped Agent token issued in 理析学情 → 设置 → Agent 优先接入中心 (lxag_...)
    LIXI_AGENT_KIND    Optional client identifier (antigravity / gemini / codex / claude_code / custom)
    LIXI_DESKTOP_HOME  Optional override for desktop runtime directory containing desktop-runtime.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def _desktop_runtime_candidates() -> list[Path]:
    paths: list[Path] = []
    override = (os.environ.get("LIXI_DESKTOP_HOME") or "").strip()
    if override:
        paths.append(Path(override) / "desktop-runtime.json")
    local_app_data = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app_data:
        paths.append(Path(local_app_data) / "LixiStudy" / "desktop-runtime.json")
    home = Path.home()
    paths.append(home / "Library" / "Application Support" / "LixiStudy" / "desktop-runtime.json")
    paths.append(home / ".local" / "share" / "LixiStudy" / "desktop-runtime.json")
    return paths


def discover_desktop_url() -> str | None:
    """Read the running local desktop service loopback URL from desktop-runtime.json (strictly 127.0.0.1)."""
    for candidate in _desktop_runtime_candidates():
        try:
            if not candidate.is_file():
                continue
            data = json.loads(candidate.read_text(encoding="utf-8"))
            url = str(data.get("url") or "").strip().rstrip("/")
            port = int(data.get("port") or 0)
            if url.startswith("http://127.0.0.1:") and 1024 <= port <= 65535 and url == f"http://127.0.0.1:{port}":
                return url
        except Exception:
            continue
    return None


def _is_loopback_url(url: str) -> bool:
    low = (url or "").strip().lower()
    return low.startswith("http://127.0.0.1:") or low.startswith("http://localhost:")


def resolve_target_url(configured_url: str) -> str:
    raw = (configured_url or "").strip().rstrip("/")
    if not raw or raw.lower() == "auto":
        return discover_desktop_url() or "http://127.0.0.1:18647"
    return raw


_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _urlopen(req: urllib.request.Request, endpoint: str, timeout: float):
    if _is_loopback_url(endpoint):
        return _LOOPBACK_OPENER.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def _post_mcp(
    endpoint: str,
    token: str,
    agent_kind: str,
    body: bytes,
    timeout: float,
    is_notification: bool,
) -> dict[str, Any] | None:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Lixi-Agent-Kind": agent_kind,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    with _urlopen(req, endpoint, timeout) as resp:
        if resp.status == 202 or is_notification:
            return None
        raw = resp.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return None
        return json.loads(raw)


def forward_jsonrpc(
    base_url: str,
    token: str,
    agent_kind: str,
    payload: dict[str, Any],
    timeout: float = 60.0,
) -> dict[str, Any] | None:
    """Send a single JSON-RPC 2.0 message to ``POST <base_url>/mcp`` with automatic desktop port fallback."""
    req_id = payload.get("id")
    is_notification = "id" not in payload or req_id is None
    target_base = resolve_target_url(base_url)
    endpoint = target_base.rstrip("/") + "/mcp"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    try:
        return _post_mcp(endpoint, token, agent_kind, body, timeout, is_notification)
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
        # If configured URL was a stale localhost port (e.g. desktop app restarted on a new port),
        # automatically discover the active desktop port and retry once.
        if _is_loopback_url(target_base):
            discovered = discover_desktop_url()
            if discovered and discovered.rstrip("/") != target_base.rstrip("/"):
                retry_endpoint = discovered.rstrip("/") + "/mcp"
                try:
                    return _post_mcp(retry_endpoint, token, agent_kind, body, timeout, is_notification)
                except urllib.error.HTTPError as retry_http:
                    if is_notification:
                        return None
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {
                            "code": -32001 if retry_http.code in (401, 403) else -32000,
                            "message": f"理析学情认证或接口错误 (HTTP {retry_http.code})",
                        },
                    }
                except Exception as retry_exc:
                    exc = retry_exc  # type: ignore[assignment]
        if is_notification:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {
                "code": -32002,
                "message": f"无法连接理析学情本地服务 ({endpoint})，请先启动理析学情桌面版：{getattr(exc, 'reason', exc)}",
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
    parser.add_argument("--url", default=os.environ.get("LIXI_API_URL", "auto"))
    parser.add_argument("--token", default=os.environ.get("LIXI_AGENT_TOKEN", ""))
    parser.add_argument("--agent-kind", default=os.environ.get("LIXI_AGENT_KIND", "antigravity"))
    args = parser.parse_args()
    return run_stdio_loop(args.url, args.token.strip(), args.agent_kind.strip() or "antigravity")


if __name__ == "__main__":
    raise SystemExit(main())
