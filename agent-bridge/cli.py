#!/usr/bin/env python3
"""Universal JSON CLI for 理析学情 Agent-First Bridge.

Designed for DeepSeek Harness, Codex CLI, Gemini CLI, shell workflows, and custom Agent runners.
Zero third-party dependencies (Python standard library only).

Examples:
    python agent-bridge/cli.py --url http://127.0.0.1:8000 --token lxag_xxx heartbeat
    python agent-bridge/cli.py jobs --job-type ai_variant
    python agent-bridge/cli.py claim 12
    python agent-bridge/cli.py submit 12 --file variant.json
    python agent-bridge/cli.py tools-schema
    python agent-bridge/cli.py openapi
    python agent-bridge/cli.py mcp-call lixi_create_draft --args '{"stage":"senior","subject":"physics","count":6}'
    python agent-bridge/cli.py self-check
    python agent-bridge/cli.py logs --level WARNING --limit 30
    python agent-bridge/cli.py grade-preview --item '{"kind":"number","key":"3/2","unit":"m/s"}' --answer "1.5 m/s"
    python agent-bridge/cli.py drafts --subject math
    python agent-bridge/cli.py submissions --subject physics
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def _discover_desktop_url() -> str | None:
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
    for cand in paths:
        try:
            if not cand.is_file():
                continue
            data = json.loads(cand.read_text(encoding="utf-8"))
            url = str(data.get("url") or "").strip().rstrip("/")
            port = int(data.get("port") or 0)
            if url.startswith("http://127.0.0.1:") and 1024 <= port <= 65535 and url == f"http://127.0.0.1:{port}":
                return url
        except Exception:
            continue
    return None


def _resolve_base_url(configured: str) -> str:
    raw = (configured or "").strip().rstrip("/")
    if not raw or raw.lower() == "auto":
        return _discover_desktop_url() or "http://127.0.0.1:18647"
    return raw


_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _urlopen(req: urllib.request.Request, url: str, timeout: float):
    if url.lower().startswith(("http://127.0.0.1:", "http://localhost:")):
        return _LOOPBACK_OPENER.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def _http_json(
    base_url: str,
    token: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> tuple[int, Any]:
    target = _resolve_base_url(base_url)
    url = target.rstrip("/") + path
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _urlopen(req, url, timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace").strip()
        try:
            parsed = json.loads(raw) if raw else {"detail": exc.reason}
        except Exception:
            parsed = {"detail": raw or str(exc.reason)}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        if target.lower().startswith(("http://127.0.0.1:", "http://localhost:")):
            discovered = _discover_desktop_url()
            if discovered and discovered.rstrip("/") != target.rstrip("/"):
                retry_url = discovered.rstrip("/") + path
                try:
                    with _urlopen(
                        urllib.request.Request(retry_url, data=data, headers=headers, method=method),
                        retry_url,
                        timeout,
                    ) as resp:
                        raw = resp.read().decode("utf-8", errors="replace").strip()
                        return resp.status, json.loads(raw) if raw else {}
                except urllib.error.HTTPError as retry_http:
                    raw = retry_http.read().decode("utf-8", errors="replace").strip()
                    try:
                        parsed = json.loads(raw) if raw else {"detail": retry_http.reason}
                    except Exception:
                        parsed = {"detail": raw or str(retry_http.reason)}
                    return retry_http.code, parsed
                except Exception as retry_exc:
                    exc = retry_exc  # type: ignore[assignment]
        return 0, {"detail": f"无法连接 {url}: {getattr(exc, 'reason', exc)}"}


def _load_json_arg(json_str: str | None, file_path: str | None) -> dict[str, Any]:
    if file_path:
        return json.loads(Path(file_path).read_text(encoding="utf-8"))
    if json_str:
        return json.loads(json_str)
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {}


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="理析学情多 Agent 通用命令行工具")
    parser.add_argument("--url", default=os.environ.get("LIXI_API_URL", "auto"))
    parser.add_argument("--token", default=os.environ.get("LIXI_AGENT_TOKEN", ""))
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("heartbeat", help="检查连通性、当前模式与首选 Agent")
    sub.add_parser("tools-schema", help="导出 OpenAI / DeepSeek Harness Function Calling 工具定义")
    sub.add_parser("openapi", help="导出豆包工作 / HTTP 插件用 OpenAPI 3.1 描述")

    p_jobs = sub.add_parser("jobs", help="拉取待处理的 Agent 协作任务")
    p_jobs.add_argument("--job-type", default="", choices=["", "ai_variant", "grade_submission", "review_hints", "innovate_question", "step_check", "distill_card"])
    p_jobs.add_argument("--limit", type=int, default=10)

    p_claim = sub.add_parser("claim", help="认领一条待办任务")
    p_claim.add_argument("job_id", type=int)

    p_submit = sub.add_parser("submit", help="提交变式题/批改/知识卡片结果并触发本地验算")
    p_submit.add_argument("job_id", type=int)
    p_submit.add_argument("--json", dest="json_body", default=None, help="JSON 字符串")
    p_submit.add_argument("--file", dest="json_file", default=None, help="JSON 文件路径")

    p_img = sub.add_parser("job-image", help="通过受限接口拉取已授权任务的单张图片（返回 base64）")
    p_img.add_argument("job_id", type=int)
    p_img.add_argument("--index", type=int, default=0)

    p_mcp = sub.add_parser("mcp-call", help="直接调用任意 MCP 工具")
    p_mcp.add_argument("tool_name")
    p_mcp.add_argument("--args", dest="json_body", default="{}")
    p_mcp.add_argument("--file", dest="json_file", default=None)

    p_wp = sub.add_parser("weak-points", help="查询学生某学科已确认薄弱点")
    p_wp.add_argument("--student-id", type=int, required=True)
    p_wp.add_argument("--subject", required=True, choices=["math", "physics", "chemistry", "biology"])

    p_draft = sub.add_parser("create-draft", help="调用本地组卷引擎生成试卷草稿（零 API）")
    p_draft.add_argument("--stage", required=True, choices=["junior", "senior"])
    p_draft.add_argument("--subject", required=True, choices=["math", "physics", "chemistry", "biology"])
    p_draft.add_argument("--blueprint", default="")
    p_draft.add_argument("--count", type=int, default=6)
    p_draft.add_argument("--target", type=int, default=65)

    p_sc = sub.add_parser("self-check", help="运行非破坏性系统与引擎一键自检（经由 MCP）")
    p_sc.add_argument("--skip-bank", action="store_true", help="跳过开源题包检查以加速")

    p_logs = sub.add_parser("logs", help="查看已自动脱敏的实时运行与报错日志（经由 MCP）")
    p_logs.add_argument("--level", default="WARNING", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    p_logs.add_argument("--category", default="")
    p_logs.add_argument("--query", default="")
    p_logs.add_argument("--limit", type=int, default=30)

    p_gp = sub.add_parser("grade-preview", help="无副作用调用理科判断引擎试判一条答案（用于自动化测试）")
    p_gp.add_argument("--item", dest="json_body", default=None, help="题目 JSON 对象")
    p_gp.add_argument("--file", dest="json_file", default=None, help="题目 JSON 文件路径")
    p_gp.add_argument("--answer", required=True, help="学生作答文本")
    p_gp.add_argument("--subject", default="", choices=["", "math", "physics", "chemistry", "biology"])
    p_gp.add_argument("--max-points", type=float, default=None)

    p_drafts = sub.add_parser("drafts", help="列出本人私有试卷草稿（经由 MCP）")
    p_drafts.add_argument("--subject", default="", choices=["", "math", "physics", "chemistry", "biology"])
    p_drafts.add_argument("--stage", default="", choices=["", "junior", "senior"])
    p_drafts.add_argument("--limit", type=int, default=15)

    p_subs = sub.add_parser("submissions", help="列出授权范围内的答卷提交记录（经由 MCP）")
    p_subs.add_argument("--subject", default="", choices=["", "math", "physics", "chemistry", "biology"])
    p_subs.add_argument("--student-id", type=int, default=None)
    p_subs.add_argument("--status", default="")
    p_subs.add_argument("--limit", type=int, default=15)

    p_sub_detail = sub.add_parser("submission-detail", help="查看单份答卷逐题得分、知识点与复核状态（经由 MCP）")
    p_sub_detail.add_argument("submission_id", type=int)

    args = parser.parse_args(argv)
    url = args.url.strip()
    token = args.token.strip()

    if args.cmd == "heartbeat":
        status, data = _http_json(url, token, "POST", "/api/v1/agent-bridge/heartbeat", {})
    elif args.cmd == "tools-schema":
        status, data = _http_json(url, token, "GET", "/api/v1/agent-bridge/tools-schema")
    elif args.cmd == "openapi":
        status, data = _http_json(url, token, "GET", "/api/v1/agent-bridge/openapi-plugin.json")
    elif args.cmd == "jobs":
        qs = urllib.parse.urlencode({k: v for k, v in {"job_type": args.job_type, "limit": args.limit}.items() if v != ""})
        status, data = _http_json(url, token, "GET", f"/api/v1/agent-bridge/jobs/next?{qs}")
    elif args.cmd == "claim":
        status, data = _http_json(url, token, "POST", f"/api/v1/agent-bridge/jobs/{args.job_id}/claim", {})
    elif args.cmd == "submit":
        payload = _load_json_arg(args.json_body, args.json_file)
        status, data = _http_json(url, token, "POST", f"/api/v1/agent-bridge/jobs/{args.job_id}/submit", payload)
    elif args.cmd == "job-image":
        rpc = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lixi_get_job_image", "arguments": {"job_id": args.job_id, "image_index": args.index}},
        }
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "mcp-call":
        tool_args = _load_json_arg(args.json_body, args.json_file)
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": args.tool_name, "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "weak-points":
        rpc = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lixi_weak_points", "arguments": {"student_id": args.student_id, "subject": args.subject}},
        }
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "create-draft":
        tool_args: dict[str, Any] = {"stage": args.stage, "subject": args.subject, "count": args.count, "target": args.target}
        if args.blueprint:
            tool_args["blueprint"] = args.blueprint
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_create_draft", "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "self-check":
        rpc = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lixi_run_self_check", "arguments": {"include_bank_check": not args.skip_bank}},
        }
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "logs":
        tool_args = {"level": args.level, "limit": args.limit}
        if args.category:
            tool_args["category"] = args.category
        if args.query:
            tool_args["query"] = args.query
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_tail_logs", "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "grade-preview":
        item_obj = _load_json_arg(args.json_body, args.json_file)
        tool_args = {"item": item_obj, "student_answer": args.answer}
        if args.subject:
            tool_args["subject"] = args.subject
        if args.max_points is not None:
            tool_args["max_points"] = args.max_points
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_grade_preview", "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "drafts":
        tool_args = {"limit": args.limit}
        if args.subject:
            tool_args["subject"] = args.subject
        if args.stage:
            tool_args["stage"] = args.stage
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_list_drafts", "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "submissions":
        tool_args = {"limit": args.limit}
        if args.subject:
            tool_args["subject"] = args.subject
        if args.student_id is not None:
            tool_args["student_id"] = args.student_id
        if args.status:
            tool_args["status"] = args.status
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "lixi_list_submissions", "arguments": tool_args}}
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    elif args.cmd == "submission-detail":
        rpc = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lixi_get_submission_detail", "arguments": {"submission_id": args.submission_id}},
        }
        status, data = _http_json(url, token, "POST", "/mcp", rpc)
    else:
        return 2

    if 200 <= status < 300:
        sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        if isinstance(data, dict):
            if data.get("error"):
                return 1
            res_obj = data.get("result")
            if isinstance(res_obj, dict) and res_obj.get("isError") is True:
                return 1
        return 0
    sys.stderr.write(json.dumps({"status": status, "error": data}, ensure_ascii=False, indent=2) + "\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
