"""Update retries use an isolated desktop, a real ZIP, and an in-memory HTTP transport."""
import hashlib
import io
import json
from types import SimpleNamespace
import zipfile

import httpx
import pytest

from app.services import updater


def package(marker=b"A"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in ("理析学情.exe", "web/index.html", "backend/server.py",
                     "runtime/python.exe", "WebView2Loader.dll", "tools/verify.py"):
            z.writestr(name, b"fake")
        z.writestr("test.bin", marker * (384 * 1024))
    return buf.getvalue()


@pytest.fixture
def server(tmp_path, monkeypatch):
    home = tmp_path / "home"
    programs = tmp_path / "programs"
    (home / "updates").mkdir(parents=True)
    monkeypatch.setattr(updater.sys, "platform", "win32")
    for k, v in {"LIXI_DESKTOP_MODE": "1", "LIXI_DESKTOP_HOME": home, "LIXI_PROGRAMS_DIR": programs,
                 "LIXI_SKIP_SHORTCUTS_FOR_TEST": "1", "LIXI_SKIP_VERIFY_FOR_TEST": "1"}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr(updater, "get_build_info", lambda: {"product_version": "1.2.0", "build_id": "build-old"})
    monkeypatch.setattr(updater, "log_event", lambda *a, **kw: None)
    state = SimpleNamespace(body=package(), requests=[], mode="normal", cache=home / "updates", programs=programs)
    name = "LixiStudy-1.2.1-Windows-x64.zip"
    url = "https://github.com/shisiyu-cmd/lixi-study/releases/download/v1.2.1/" + name

    def release(**kwargs):
        return {"tag_name": "v1.2.1", "assets": [{
            "name": name, "browser_download_url": url, "size": len(state.body),
            "digest": "sha256:" + hashlib.sha256(state.body).hexdigest(),
        }]}

    def handle(request):
        offset = request.headers.get("range")
        state.requests.append(offset)
        if offset and state.mode != "ignore":
            start = int(offset[6:-1])
            n = len(state.body)
            if state.mode == "reject":
                return httpx.Response(416, headers={"Content-Range": f"bytes */{n}"})
            claimed = start + int(state.mode == "invalid")
            return httpx.Response(206, content=state.body[start:],
                                  headers={"Content-Range": f"bytes {claimed}-{n - 1}/{n}"})
        return httpx.Response(200, content=state.body)

    client = httpx.Client
    monkeypatch.setattr(updater, "_fetch_latest_release_json", release)
    monkeypatch.setattr(updater.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(handle), **kw))
    return state


def events(**kw):
    for frame in updater.stream_desktop_update(**kw):
        yield json.loads(frame.split("data:", 1)[1])


def pause(stage):
    stream = events()
    try:
        for event in stream:
            if event["stage"] == stage and (stage != "downloading" or event["downloaded_bytes"] > 0):
                return event
        pytest.fail(f"did not reach {stage}: {event}")
    finally:
        stream.close()


@pytest.mark.parametrize("stage", ["verifying", "extracting", "self_check", "switching"])
def test_retry_whole_package_without_another_get(server, stage):
    pause(stage)
    assert list(events())[-1]["stage"] == "ready"
    assert server.requests == [None]
    assert len(list(server.programs.glob("build-*"))) == 1


def test_partial_download_resumes_from_exact_offset(server):
    saved = pause("downloading")["downloaded_bytes"]
    assert 0 < saved < len(server.body)
    assert list(events())[-1]["stage"] == "ready"
    assert server.requests == [None, f"bytes={saved}-"]


def test_pause_at_last_byte_and_restart_from_disk(server):
    stream = events()
    for e in stream:
        if e.get("downloaded_bytes") == len(server.body):
            break
    else:
        pytest.fail("missing last download event")
    stream.close()
    assert updater.check_for_updates(force=True)["cached_bytes"] == len(server.body)
    ready = list(events())[-1]
    assert ready["stage"] == "ready"
    assert list(events())[-1]["installed_build"] == ready["installed_build"]
    assert server.requests == [None]


@pytest.mark.parametrize("mode", ["ignore", "reject"])
def test_range_fallback_does_not_append_a_whole_response(server, mode):
    n = pause("downloading")["downloaded_bytes"]
    server.mode = mode
    result = list(events())
    assert result[-1]["stage"] == "ready"
    assert any("从头" in e["message"] for e in result)
    assert server.requests == [None, f"bytes={n}-"] + ([None] if mode == "reject" else [])


def test_bad_content_range_preserves_partial_without_writing(server):
    n = pause("downloading")["downloaded_bytes"]
    assert updater.check_for_updates(force=True)["cached_bytes"] == n
    server.mode = "invalid"
    result = list(events())[-1]
    assert result["stage"] == "error" and "续传范围" in result["message"]
    assert next(server.cache.glob("*.part")).read_bytes() == server.body[:n]
    assert not list(server.programs.glob("build-*"))
    server.mode = "normal"
    assert list(events())[-1]["stage"] == "ready"
    assert server.requests == [None, f"bytes={n}-", f"bytes={n}-"]


def test_complete_cache_is_rehashed_and_repaired_if_tampered(server):
    pause("extracting")
    archive = next(server.cache.glob("*.zip"))
    archive.write_bytes(bytes(len(server.body)))
    assert list(events())[-1]["stage"] == "ready"
    assert server.requests == [None, None]
    assert archive.read_bytes() == server.body


def test_same_tag_new_digest_invalidates_cache_and_old_partial(server):
    pause("downloading")
    server.body = package(b"B")
    pause("extracting")
    server.body = package(b"C")
    assert list(events())[-1]["stage"] == "ready"
    assert server.requests == [None, None, None]
    assert [p.read_bytes() for p in server.cache.iterdir()] == [server.body]


def test_complete_legacy_match_only(server):
    legacy = server.cache / "download-123456abcdef.zip"
    legacy.write_bytes(server.body)
    unrelated = server.cache / "private.zip"
    unrelated.write_bytes(b"unrelated")
    assert list(events())[-1]["stage"] == "ready"
    assert not server.requests
    assert unrelated.read_bytes() == b"unrelated"


def test_install_failure_keeps_verified_package_and_releases_lock(server, monkeypatch):
    original = updater.safe_extract_zip
    calls = []
    monkeypatch.setattr(updater, "backup_desktop_database", lambda *a: calls.append(1))
    pause("downloading")
    assert not calls

    def fail(*a):
        raise OSError("disk full")

    monkeypatch.setattr(updater, "safe_extract_zip", fail)
    assert list(events())[-1]["stage"] == "error"
    assert not list(server.programs.glob("build-*"))
    monkeypatch.setattr(updater, "safe_extract_zip", original)
    assert list(events())[-1]["stage"] == "ready"
    assert len(server.requests) == 2 and server.requests[-1].startswith("bytes=")
    assert len(calls) == 2


def test_concurrent_update_or_rollback_cannot_disturb_download(server):
    first = events()
    next(first)
    try:
        assert list(events())[-1]["stage"] == "busy"
        with pytest.raises(ValueError, match="正在执行"):
            updater.rollback_desktop_update()
    finally:
        first.close()
    assert list(events())[-1]["stage"] == "ready"
