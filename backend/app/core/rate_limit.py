"""Lightweight thread-safe in-memory sliding-window rate limiter."""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int, detail: str = "操作过于频繁，请稍后再试"):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.detail = detail
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def _prune(self, q: deque[float], cutoff: float) -> None:
        while q and q[0] <= cutoff:
            q.popleft()

    def _sweep_stale(self, cutoff: float) -> None:
        if len(self._hits) > 4096:
            stale = [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]
            for k in stale:
                del self._hits[k]

    def check_only(self, key: str) -> None:
        """Raise 429 if key has reached the window cap, without recording a new hit."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                return
            self._prune(q, cutoff)
            if len(q) >= self.max_requests:
                raise HTTPException(status_code=429, detail=self.detail)

    def record(self, key: str) -> None:
        """Record one hit for key (e.g. failed login attempt)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                q = deque()
                self._hits[key] = q
            self._prune(q, cutoff)
            q.append(now)
            self._sweep_stale(cutoff)

    def check(self, key: str) -> None:
        """Atomically check cap and record one hit."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                q = deque()
                self._hits[key] = q
            self._prune(q, cutoff)
            if len(q) >= self.max_requests:
                raise HTTPException(status_code=429, detail=self.detail)
            q.append(now)
            self._sweep_stale(cutoff)

    def clear_key(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# Shared limiters (reset cleanly inside pytest fixtures)
auth_login_fail_limiter = RateLimiter(8, 300, "该账号连续登录失败过多，请 5 分钟后再试")
auth_login_ip_fail_limiter = RateLimiter(30, 300, "当前网络连续登录失败过多，请稍后再试")
auth_login_ip_burst_limiter = RateLimiter(120, 60, "当前网络登录请求过于频繁，请 1 分钟后再试")
auth_login_limiter = auth_login_fail_limiter  # Backwards-compatible alias
auth_register_limiter = RateLimiter(10, 60, "注册请求过于频繁，请 1 分钟后再试")
ai_innovate_limiter = RateLimiter(12, 60, "创新题合成过于频繁，请稍后再试")
