#!/usr/bin/env python3
"""Autonomous Resident Agent Job Consumer (Worker) for 理析学情.

Zero external dependencies (Python standard library only).
Continuously sends heartbeats (keeping the Agent status "online" in Settings), polls
``/api/v1/agent-bridge/jobs/next``, claims pending jobs atomically, downloads scoped job
images to an ephemeral temporary folder via ``/api/v1/agent-bridge/jobs/{id}/images/{idx}``,
dispatches the job to a local Agent CLI or custom handler command, submits the structured
JSON result back through server-side verification gates (always landing grading results in
``review_needed``), and cleans up temporary files after every job.

Examples:
    # Unattended polling with a custom JSON handler command (reads job JSON from stdin, writes result JSON to stdout)
    python agent-bridge/worker.py --url auto --token lxag_xxx --exec "python my_handler.py"

    # Unattended polling using local Codex CLI / Gemini CLI
    python agent-bridge/worker.py --url auto --token lxag_xxx --runner codex
    python agent-bridge/worker.py --url auto --token lxag_xxx --runner gemini

    # Single-cycle execution (great for cron/scheduled jobs or automated tests)
    python agent-bridge/worker.py --url auto --token lxag_xxx --exec "python my_handler.py" --once
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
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


def _http_raw(
    base_url: str,
    token: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> tuple[int, bytes, str]:
    target = _resolve_base_url(base_url)
    url = target.rstrip("/") + path
    headers: dict[str, str] = {"Accept": "*/*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _urlopen(req, url, timeout) as resp:
            return resp.status, resp.read(), str(resp.headers.get("Content-Type") or "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), str(exc.headers.get("Content-Type") or "")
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
                        return resp.status, resp.read(), str(resp.headers.get("Content-Type") or "")
                except urllib.error.HTTPError as retry_http:
                    return retry_http.code, retry_http.read(), str(retry_http.headers.get("Content-Type") or "")
                except Exception as retry_exc:
                    exc = retry_exc  # type: ignore[assignment]
        return 0, str(getattr(exc, "reason", exc)).encode("utf-8"), "text/plain"


def _http_json(
    base_url: str,
    token: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> tuple[int, Any]:
    status, raw, _ = _http_raw(base_url, token, method, path, body=body, timeout=timeout)
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return status, {}
    try:
        return status, json.loads(text)
    except Exception:
        return status, {"detail": text}


def extract_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from CLI stdout, tolerating markdown code fences or <think> reasoning tags."""
    s = re.sub(r"<think>[\s\S]*?</think>", "", (text or ""), flags=re.IGNORECASE).strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, flags=re.IGNORECASE)
    if fence:
        s = fence.group(1).strip()
    try:
        parsed = json.loads(s)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        parsed = json.loads(s[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("外部处理器未输出合法 JSON 对象")


def _download_job_images(base_url: str, token: str, job: dict[str, Any], images_dir: Path) -> list[str]:
    job_id = int(job["id"])
    payload = job.get("payload") or {}
    count = int(payload.get("image_count") or len(payload.get("raw_images") or []))
    saved: list[str] = []
    for idx in range(count):
        st, raw, ctype = _http_raw(base_url, token, "GET", f"/api/v1/agent-bridge/jobs/{job_id}/images/{idx}")
        if st != 200 or not raw:
            continue
        ext = ".png" if "png" in ctype.lower() else ".webp" if "webp" in ctype.lower() else ".jpg"
        out_file = images_dir / f"page_{idx + 1}{ext}"
        out_file.write_bytes(raw)
        saved.append(str(out_file))
    return saved


def _split_command(cmd: str) -> list[str]:
    parts = shlex.split(cmd, posix=(os.name != "nt"))
    if os.name != "nt":
        return parts
    cleaned: list[str] = []
    for tok in parts:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
            tok = tok[1:-1]
        cleaned.append(tok)
    return cleaned


def _invoke_handler(
    *,
    job: dict[str, Any],
    image_files: list[str],
    work_dir: Path,
    exec_cmd: str | None,
    runner: str | None,
    timeout: float,
) -> dict[str, Any]:
    job_file = work_dir / "job.json"
    prompt_file = work_dir / "prompt.txt"
    envelope = {
        "job": job,
        "image_files": image_files,
        "images_dir": str(work_dir),
    }
    job_file.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
    prompt_text = str(job.get("prompt") or "")
    if image_files:
        prompt_text += "\n\n[本地临时图片文件]\n" + "\n".join(f"- 第 {i + 1} 页: {p}" for i, p in enumerate(image_files))
    prompt_text += "\n\n请仅输出严格合法的 JSON 对象（不要附加额外解释文字）。"
    prompt_file.write_text(prompt_text, encoding="utf-8")

    if exec_cmd:
        formatted = (
            exec_cmd.replace("{job_file}", str(job_file))
            .replace("{prompt_file}", str(prompt_file))
            .replace("{images_dir}", str(work_dir))
        )
        args = _split_command(formatted)
        proc = subprocess.run(
            args,
            input=json.dumps(envelope, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    elif runner in ("codex", "gemini", "claude"):
        exe = shutil.which(runner)
        if not exe:
            raise RuntimeError(f"本机 PATH 中未找到 `{runner}` CLI，请先安装或改用 --exec 自定义处理器")
        if runner == "codex":
            cmd = [exe, "exec", prompt_text]
        elif runner == "gemini":
            cmd = [exe, "-p", prompt_text]
        else:
            cmd = [exe, "-p", prompt_text]
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    else:
        raise ValueError("必须指定 --exec 或 --runner（codex / gemini / claude）")

    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        raise RuntimeError(f"外部处理器退出码 {proc.returncode}: {err_tail}")
    return extract_json_object(proc.stdout)


def _release_job(base_url: str, token: str, job_id: int, *, reason: str, retryable: bool, max_retries: int = 3) -> dict[str, Any]:
    st, data = _http_json(
        base_url,
        token,
        "POST",
        f"/api/v1/agent-bridge/jobs/{job_id}/release",
        {"reason": str(reason or "")[:500], "retryable": bool(retryable), "max_retries": int(max_retries)},
    )
    job_status = data.get("status") if isinstance(data, dict) else None
    ok = (200 <= st < 300) and job_status in ("pending", "rejected")
    return {
        "release_http_status": st,
        "release_ok": ok,
        "released_to": job_status if ok else None,
        "release_error": None if ok else (f"释放失败 (HTTP {st})" if st else "释放失败（网络异常或超时）"),
    }


def run_once(
    *,
    base_url: str,
    token: str,
    job_type: str = "",
    exec_cmd: str | None = None,
    runner: str | None = None,
    handler_timeout: float = 180.0,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Send heartbeat, poll pending (and lease-expired) jobs, claim & process up to 5 jobs in one pass."""
    hb_status, hb_data = _http_json(base_url, token, "POST", "/api/v1/agent-bridge/heartbeat", {})
    if hb_status != 200:
        return {"ok": False, "heartbeat_status": hb_status, "error": hb_data, "processed": []}

    qs = urllib.parse.urlencode(
        {k: v for k, v in {"job_type": job_type, "limit": 5, "prompt_mode": "worker"}.items() if v != ""}
    )
    st, jobs = _http_json(base_url, token, "GET", f"/api/v1/agent-bridge/jobs/next?{qs}")
    if st != 200 or not isinstance(jobs, list):
        return {"ok": False, "jobs_status": st, "error": jobs, "processed": []}

    processed: list[dict[str, Any]] = []
    for raw_job in jobs:
        jid = int(raw_job["id"])
        cst, claimed = _http_json(base_url, token, "POST", f"/api/v1/agent-bridge/jobs/{jid}/claim?prompt_mode=worker", {})
        if cst != 200:
            processed.append({"job_id": jid, "status": "claim_skipped", "http_status": cst})
            continue
        with tempfile.TemporaryDirectory(prefix=f"lixi-job-{jid}-") as td:
            work_dir = Path(td)
            img_files = _download_job_images(base_url, token, claimed, work_dir)
            try:
                result_payload = _invoke_handler(
                    job=claimed,
                    image_files=img_files,
                    work_dir=work_dir,
                    exec_cmd=exec_cmd,
                    runner=runner,
                    timeout=handler_timeout,
                )
                sst, submitted = _http_json(
                    base_url, token, "POST", f"/api/v1/agent-bridge/jobs/{jid}/submit", result_payload
                )
                if 200 <= sst < 300:
                    processed.append(
                        {
                            "job_id": jid,
                            "job_type": claimed.get("job_type"),
                            "status": "submitted",
                            "http_status": sst,
                            "detail": None,
                        }
                    )
                else:
                    detail_txt = (
                        str(submitted.get("detail") or submitted)
                        if isinstance(submitted, dict)
                        else str(submitted)
                    )
                    # 4xx means deterministic schema/business rejection -> halt in rejected with reason;
                    # 0 / 5xx means transient transport/server error -> release back to pending for retry.
                    retryable_submit = sst == 0 or sst >= 500
                    rel = _release_job(
                        base_url,
                        token,
                        jid,
                        reason=f"提交被拒 (HTTP {sst}): {detail_txt}",
                        retryable=retryable_submit,
                        max_retries=max_retries,
                    )
                    processed.append(
                        {
                            "job_id": jid,
                            "job_type": claimed.get("job_type"),
                            "status": "submit_rejected",
                            "http_status": sst,
                            "detail": detail_txt[:240],
                            "release_http_status": rel["release_http_status"],
                            "release_ok": rel["release_ok"],
                            "released_to": rel["released_to"],
                            "release_error": rel["release_error"],
                        }
                    )
            except Exception as exc:
                err_msg = str(exc)[:300]
                rel = _release_job(
                    base_url,
                    token,
                    jid,
                    reason=f"处理器异常: {err_msg}",
                    retryable=True,
                    max_retries=max_retries,
                )
                processed.append(
                    {
                        "job_id": jid,
                        "job_type": claimed.get("job_type"),
                        "status": "handler_error",
                        "error": err_msg,
                        "release_http_status": rel["release_http_status"],
                        "release_ok": rel["release_ok"],
                        "released_to": rel["released_to"],
                        "release_error": rel["release_error"],
                    }
                )
    return {"ok": True, "heartbeat": hb_data.get("preferred_agent"), "processed": processed}


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="理析学情常驻 Agent 自动接单消费进程")
    parser.add_argument("--url", default=os.environ.get("LIXI_API_URL", "auto"))
    parser.add_argument("--token", default=os.environ.get("LIXI_AGENT_TOKEN", ""))
    parser.add_argument("--job-type", default="", choices=["", "ai_variant", "grade_submission", "review_hints", "innovate_question", "step_check", "distill_card"])
    parser.add_argument("--exec", dest="exec_cmd", default=None, help="自定义处理命令（支持 {job_file} / {prompt_file} / {images_dir}）")
    parser.add_argument("--runner", default=None, choices=["codex", "gemini", "claude"], help="直接调用本机已安装的 Agent CLI")
    parser.add_argument("--interval", type=float, default=3.0, help="轮询间隔秒数（默认 3.0）")
    parser.add_argument("--timeout", type=float, default=180.0, help="单任务处理器超时秒数（默认 180）")
    parser.add_argument("--max-retries", type=int, default=3, help="临时异常最大重试次数（默认 3）")
    parser.add_argument("--once", action="store_true", help="仅执行一轮心跳与接单后退出")
    args = parser.parse_args(argv)

    token = args.token.strip()
    if not token:
        sys.stderr.write(json.dumps({"error": "请通过 --token 或环境变量 LIXI_AGENT_TOKEN 提供 lxag_... 令牌"}, ensure_ascii=False) + "\n")
        return 2
    if not args.exec_cmd and not args.runner:
        sys.stderr.write(json.dumps({"error": "请指定 --exec <处理命令> 或 --runner <codex|gemini|claude>"}, ensure_ascii=False) + "\n")
        return 2

    if args.once:
        res = run_once(
            base_url=args.url,
            token=token,
            job_type=args.job_type,
            exec_cmd=args.exec_cmd,
            runner=args.runner,
            handler_timeout=args.timeout,
            max_retries=max(1, int(args.max_retries)),
        )
        sys.stdout.write(json.dumps(res, ensure_ascii=False, indent=2) + "\n")
        has_err = (not res.get("ok")) or any(
            p.get("status") in ("submit_rejected", "handler_error") for p in (res.get("processed") or [])
        )
        return 1 if has_err else 0

    interval = max(1.0, float(args.interval))
    sys.stdout.write(
        json.dumps({"event": "worker_started", "url": args.url, "interval_sec": interval, "runner": args.runner or "exec"}, ensure_ascii=False) + "\n"
    )
    sys.stdout.flush()
    first_hb_emitted = False
    try:
        while True:
            res = run_once(
                base_url=args.url,
                token=token,
                job_type=args.job_type,
                exec_cmd=args.exec_cmd,
                runner=args.runner,
                handler_timeout=args.timeout,
                max_retries=max(1, int(args.max_retries)),
            )
            if res.get("ok") and not first_hb_emitted:
                first_hb_emitted = True
                sys.stdout.write(
                    json.dumps(
                        {
                            "event": "heartbeat_ok",
                            "preferred_agent": res.get("heartbeat"),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                sys.stdout.flush()
            if not res.get("ok") or res.get("processed"):
                sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
