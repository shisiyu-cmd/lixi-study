"""Tests for curated AI provider selection, live /models discovery, credential isolation, SSRF guards, and RBAC."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from app.core.config import get_settings
from app.services import ai_providers

API = "/api/v1"


def _register_teacher_and_student(client):
    uid = uuid4().hex[:6]
    reg = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"ai_{uid}@school.test",
            "full_name": "陈老师",
            "password": "Password123!",
            "portal": "teacher",
            "tenant_name": f"模型设置测试校{uid}",
            "tenant_type": "school",
        },
    ).json()
    t_hdr = {"Authorization": "Bearer " + reg["access_token"]}
    cid = client.get(API + "/classrooms", headers=t_hdr).json()[0]["id"]
    stu = client.post(
        API + "/students",
        headers=t_hdr,
        json={"name": "小宇", "classroom_id": cid, "stage": "senior", "grade_label": "高二"},
    ).json()
    client.put(API + f"/students/{stu['id']}/pin", headers=t_hdr, json={"pin": "123456"})
    s_tok = client.post(API + "/auth/study", json={"sid": stu["sid"], "pin": "123456"}).json()["access_token"]
    s_hdr = {"Authorization": "Bearer " + s_tok, "X-Portal": "student"}
    return t_hdr, s_hdr


def test_ai_provider_selection_ssrf_guard_and_rbac(client):
    t_hdr, s_hdr = _register_teacher_and_student(client)

    # 1) GET /system/ai-settings exposes provider catalog & active provider_id
    res = client.get(API + "/system/ai-settings", headers=t_hdr)
    assert res.status_code == 200, res.text
    data = res.json()
    pids = {p["id"] for p in data["providers"]}
    assert {"dashscope", "zhipu", "siliconflow", "deepseek", "gemini", "openai", "openrouter"} <= pids
    assert data["provider_id"] in pids

    # 2) Switching to a curated provider + model persists cleanly
    upd = client.put(
        API + "/system/ai-settings",
        headers=t_hdr,
        json={"provider_id": "zhipu", "vision_model": "glm-4.5v"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["provider_id"] == "zhipu"
    assert upd.json()["vision_base_url"] == "https://open.bigmodel.cn/api/paas/v4"
    assert upd.json()["vision_model"] == "glm-4.5v"

    after = client.get(API + "/system/ai-settings", headers=t_hdr).json()
    assert after["provider_id"] == "zhipu"
    assert after["effective_base_url"] == "https://open.bigmodel.cn/api/paas/v4"
    assert after["effective_model"] == "glm-4.5v"

    # 3) Untrusted arbitrary SSRF URLs and unknown provider_ids are strictly rejected (400)
    assert (
        client.put(
            API + "/system/ai-settings",
            headers=t_hdr,
            json={"vision_base_url": "http://169.254.169.254/latest/meta-data", "vision_model": "evil"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            API + "/system/ai-settings",
            headers=t_hdr,
            json={"provider_id": "unknown_vendor", "vision_model": "x"},
        ).status_code
        == 400
    )
    assert (
        client.put(
            API + "/system/ai-settings",
            headers=t_hdr,
            json={"provider_id": "zhipu", "vision_base_url": "https://evil.example/v1"},
        ).status_code
        == 400
    )

    # 4) Student cannot read /system/ai-models or update /system/ai-settings
    assert client.get(API + "/system/ai-models", headers=s_hdr).status_code == 403
    assert client.put(API + "/system/ai-settings", headers=s_hdr, json={"provider_id": "zhipu"}).status_code == 403


def test_ai_models_live_discovery_filtering_fallback_and_key_isolation(client, monkeypatch):
    t_hdr, _ = _register_teacher_and_student(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "VISION_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    monkeypatch.setattr(settings, "VISION_API_KEY", "sk-dashscope-test-secret")
    monkeypatch.delenv("ZHIPU_API_KEY", raising=False)
    monkeypatch.delenv("BIGMODEL_API_KEY", raising=False)

    # 1) Key isolation: DashScope VISION_API_KEY must NOT be sent when querying Zhipu
    called_urls: list[tuple[str, str]] = []

    def fake_get(url, headers=None, timeout=None, follow_redirects=False):
        called_urls.append((url, (headers or {}).get("Authorization", "")))
        return SimpleNamespace(
            status_code=200,
            json=lambda: {
                "data": [
                    {"id": "text-embedding-v3"},
                    {"id": "cosyvoice-v1"},
                    {"id": "qwen-max"},
                    {"id": "qwen3-vl-plus"},
                    {"id": "qwen2.5-vl-72b-instruct"},
                ]
            },
        )

    monkeypatch.setattr(ai_providers.httpx, "get", fake_get)

    zhipu_res = client.get(API + "/system/ai-models?provider_id=zhipu", headers=t_hdr)
    assert zhipu_res.status_code == 200, zhipu_res.text
    z_data = zhipu_res.json()
    assert z_data["source"] == "preset"
    assert z_data["has_api_key"] is False
    assert called_urls == []  # Never leaked DashScope key to Zhipu!
    assert any(m["id"] == "glm-4.5v" for m in z_data["models"])

    # 2) Live fetch on DashScope filters out embedding/audio and prioritizes recommended vision models
    ds_res = client.get(API + "/system/ai-models?provider_id=dashscope", headers=t_hdr)
    assert ds_res.status_code == 200, ds_res.text
    ds_data = ds_res.json()
    assert ds_data["source"] == "live"
    assert ds_data["has_api_key"] is True
    assert len(called_urls) == 1
    assert called_urls[0][0] == "https://dashscope.aliyuncs.com/compatible-mode/v1/models"
    ids = [m["id"] for m in ds_data["models"]]
    assert "text-embedding-v3" not in ids and "cosyvoice-v1" not in ids
    assert ids[0] == "qwen3-vl-plus"
    assert "qwen2.5-vl-72b-instruct" in ids and "qwen-max" in ids

    # 3) Dedicated per-provider env var enables live discovery for Zhipu
    monkeypatch.setenv("ZHIPU_API_KEY", "sk-zhipu-dedicated")
    z2 = client.get(API + "/system/ai-models?provider_id=zhipu", headers=t_hdr).json()
    assert z2["source"] == "live" and z2["has_api_key"] is True
    assert called_urls[-1] == ("https://open.bigmodel.cn/api/paas/v4/models", "Bearer sk-zhipu-dedicated")

    # 4) Remote timeout / HTTP error falls back cleanly to preset models (200 OK, never 500)
    def boom(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(ai_providers.httpx, "get", boom)
    fb = client.get(API + "/system/ai-models?provider_id=dashscope", headers=t_hdr)
    assert fb.status_code == 200
    assert fb.json()["source"] == "preset"
    assert any(m["id"] == "qwen3-vl-plus" for m in fb.json()["models"])
