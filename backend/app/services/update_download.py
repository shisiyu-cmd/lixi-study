"""Content-addressed Windows update cache. A file's name or length never proves integrity."""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re
import time
from typing import Callable, Iterator

import httpx


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class ReleaseCache:
    def __init__(self, directory: Path, sha: str, size: int):
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or size < 0:
            raise ValueError("安装包校验信息无效")
        self.directory = directory
        self.sha = sha
        self.size = size
        self.archive = directory / f"update-{sha}.zip"
        self.partial = directory / f"update-{sha}.part"

    def cached_bytes(self) -> int:
        """Cheap UI hint only. Never hash a large archive in the check endpoint."""
        try:
            for p in (self.archive, self.partial):
                if p.is_file() and not p.is_symlink():
                    n = p.stat().st_size
                    if n and (not self.size or n <= self.size):
                        return n
        except OSError:
            pass
        return 0

    def _reuse(self) -> bool:
        for p in (self.archive, self.partial):
            if p.is_symlink() or (p.exists() and (not p.is_file() or p.stat().st_nlink > 1)):
                raise ValueError("更新缓存路径异常，已停止安装")
            if not p.exists():
                continue
            length = p.stat().st_size
            if p == self.partial and self.size and length < self.size:
                continue
            if (not self.size or length == self.size) and hmac.compare_digest(_digest(p), self.sha):
                if p == self.partial:
                    p.replace(self.archive)
                return True
            if p == self.archive or self.size:
                p.unlink()
        # A pre-1.2.7 crash may have left a complete, randomly named ZIP.
        # Only adopt an exact match. Never append to an unidentified old download.
        if self.size:
            for p in self.directory.glob("download-*.zip"):
                if not re.fullmatch(r"download-[0-9a-f]{12}\.zip", p.name) or p.is_symlink():
                    continue
                try:
                    if (p.is_file() and p.stat().st_nlink == 1 and p.stat().st_size == self.size
                            and hmac.compare_digest(_digest(p), self.sha)):
                        p.replace(self.archive)
                        return True
                except OSError:
                    continue
        return False

    def prune_older(self) -> None:
        """Keep the last successful ZIP for retries, never prune during a transfer."""
        try:
            for p in self.directory.glob("update-*"):
                if (p != self.archive and re.fullmatch(r"update-[0-9a-f]{64}\.(zip|part)", p.name)
                        and not p.is_symlink() and p.is_file()):
                    p.unlink(missing_ok=True)
        except OSError:
            pass

    def _progress(self, done: int, message: str, speed: int = 0) -> dict:
        return {
            "stage": "downloading", "percent": 10 + (int(62 * done / self.size) if self.size else 0),
            "downloaded_bytes": done, "total_bytes": self.size, "speed_bps": speed, "message": message,
        }

    def prepare(self, url: str, user_agent: str, validate_url: Callable[[str], str]) -> Iterator[dict]:
        saved = self.cached_bytes()
        if saved and (not self.size or saved == self.size):
            yield {"stage": "verifying", "percent": 75, "message": "正在重新校验本地安装包的 SHA-256…"}
        if self._reuse():
            yield {"stage": "verifying", "percent": 76, "message": "本地安装包已通过 SHA-256 校验，跳过下载。"}
            return

        offset = self.partial.stat().st_size if self.partial.exists() else 0
        yield self._progress(offset, "准备从上次进度继续下载…" if offset else "准备下载安装包…")
        timeout = httpx.Timeout(connect=20.0, read=60.0, write=30.0, pool=20.0)
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            while True:
                headers = {"User-Agent": user_agent, "Accept-Encoding": "identity"}
                if offset:
                    headers["Range"] = f"bytes={offset}-"
                with client.stream("GET", url, headers=headers) as resp:
                    validate_url(str(resp.url))
                    if resp.status_code == 416 and offset:
                        # At most one retry without Range. Preserve the partial until a valid 200.
                        offset = 0
                        yield self._progress(0, "服务器拒绝续传，将从头下载。")
                        continue
                    resp.raise_for_status()
                    if resp.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ValueError("更新服务器返回了非原始字节流，已停止下载")
                    if resp.status_code == 206:
                        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", resp.headers.get("content-range", ""))
                        if not match or not offset:
                            raise ValueError("服务器返回的续传范围无效")
                        start, end, total = map(int, match.groups())
                        if start != offset or end < start or end != total - 1 or (self.size and self.size != total):
                            raise ValueError("服务器返回的续传范围不匹配，已保留原进度")
                        self.size = total
                    elif resp.status_code == 200:
                        if offset:
                            offset = 0
                            yield self._progress(0, "服务器不支持续传，将使用本次响应从头下载。")
                    else:
                        raise ValueError(f"安装包下载响应异常（HTTP {resp.status_code}）")
                    length = resp.headers.get("content-length")
                    if length is not None:
                        if not length.isdigit() or (self.size and int(length) + offset != self.size):
                            raise ValueError("安装包长度与发布信息不一致，已停止下载")
                        self.size = int(length) + offset
                    yield from self._write(resp, offset)
                    break

        yield {"stage": "verifying", "percent": 75, "message": "下载完成，正在核验整个安装包的 SHA-256…"}
        if not hmac.compare_digest(_digest(self.partial), self.sha):
            self.partial.unlink(missing_ok=True)
            raise ValueError("SHA-256 校验不匹配，已删除损坏的安装包，请重新下载")
        self.partial.replace(self.archive)

    def _write(self, resp: httpx.Response, offset: int) -> Iterator[dict]:
        done = offset
        start = time.monotonic()
        last_emit = None
        with self.partial.open("ab" if offset else "wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=128 * 1024):
                if not chunk:
                    continue
                if self.size and done + len(chunk) > self.size:
                    raise ValueError("下载内容超出安装包大小，已停止写入")
                fh.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if last_emit is None or now - last_emit >= 0.25 or done == self.size:
                    fh.flush()
                    last_emit = now
                    speed = int((done - offset) / max(0.05, now - start))
                    mib = 1024 * 1024
                    total = f" / {self.size / mib:.1f}" if self.size else ""
                    action = "正在续传" if offset else "正在下载"
                    yield self._progress(done, f"{action} {done / mib:.1f}{total} MB（{speed / mib:.1f} MB/s）", speed)
            if self.size and done != self.size:
                raise ValueError("下载中断，已保存进度，请继续下载")
            os.fsync(fh.fileno())
