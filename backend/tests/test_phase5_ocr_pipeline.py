"""Phase-5 tests: layout segmentation, two-stage concurrent VLM parser, SymPy check, OCR sidecar bridge."""

from __future__ import annotations

import importlib.util
import json
import socket
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.services.layout import detect_question_regions_file
from app.services.ocr_bridge import recognize_crop_local
from app.services.parser import vision_parser


def _make_exam_photo(path: Path):
    img = Image.new("RGB", (900, 1200), "white")
    draw = ImageDraw.Draw(img)
    for top in (90, 330, 620):
        draw.rectangle([70, top, 820, top + 80], fill="black")
        draw.rectangle([70, top + 110, 700, top + 150], fill="black")
    img.save(path, format="JPEG", quality=92)


def test_layout_segments_question_bands_in_reading_order(tmp_path: Path):
    photo = tmp_path / "中文路径_试卷页.jpg"
    _make_exam_photo(photo)
    blocks = detect_question_regions_file(photo, max_blocks=12)
    assert len(blocks) == 3
    assert [b["order"] for b in blocks] == [1, 2, 3]
    ys = [b["box"][1] for b in blocks]
    assert ys == sorted(ys)
    for b in blocks:
        x1, y1, x2, y2 = b["box"]
        assert 0 <= x1 < x2 <= 1000 and 0 <= y1 < y2 <= 1000
        assert b["width_ratio"] > 0.4 and b["height_ratio"] > 0.02


def test_sympy_arithmetic_dual_channel_check():
    assert vision_parser.sympy_verify_arithmetic("12+3=15") is True
    assert vision_parser.sympy_verify_arithmetic("12+3=16") is False
    assert vision_parser.sympy_verify_arithmetic("答：选 C") is None


def _two_stage_fake_openai(calls: list[dict], threads: list[str]):
    class _Completions:
        def create(self, **kwargs):
            threads.append(threading.current_thread().name)
            text_parts = []
            for block in kwargs.get("messages", [])[0].get("content", []):
                if block.get("type") == "text":
                    text_parts.append(block.get("text", ""))
            prompt = "\n".join(text_parts)
            calls.append({"model": kwargs.get("model"), "prompt": prompt})
            n = len(calls)
            q = {
                "question_no": str(n),
                "question_type": "choice",
                "stem_latex": f"第 {n} 题：$1+1=2$ 是否成立？",
                "figure_desc": None,
                "student_answer_summary": "学生选 A，正确",
                "max_score": 5.0,
                "red_score": None,
                "rubric": [
                    {"name": "结论正确", "points": 5.0, "status": "hit", "evidence": "12+3=15 核验一致", "confidence": 0.95}
                ],
                "is_correct": True,
                "error_type": None,
                "ai_analysis": "基础题作答正确。",
                "confidence": 0.95,
                "knowledge_codes": ["SP-01"],
            }
            content = json.dumps({"question": q}, ensure_ascii=False)
            msg = SimpleNamespace(content=content)
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    class _Chat:
        completions = _Completions()

    class FakeOpenAI:
        def __init__(self, *args, **kwargs):
            self.chat = _Chat()

    return FakeOpenAI


def test_two_stage_parser_uses_layout_blocks_local_ocr_sympy_and_threads(tmp_path: Path, monkeypatch):
    photo = tmp_path / "page.jpg"
    _make_exam_photo(photo)
    calls: list[dict] = []
    threads: list[str] = []
    blocks = [
        {"box": [60, 70, 910, 170], "order": 1},
        {"box": [60, 320, 860, 420], "order": 2},
    ]
    monkeypatch.setattr(vision_parser, "detect_question_regions_file", lambda path, max_blocks=16: blocks)
    monkeypatch.setattr(
        vision_parser,
        "recognize_crop_local",
        lambda path, box=None, timeout=4.0: {"text": "12+3=15", "confidence": 0.91, "provider": "rapidocr"},
    )
    monkeypatch.setattr(vision_parser, "OpenAI", _two_stage_fake_openai(calls, threads))
    settings = vision_parser.get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "test-key")
    monkeypatch.setattr(settings, "VISION_FALLBACK_DEMO", False)
    monkeypatch.setattr(settings, "TWO_STAGE_PARSE", True)
    monkeypatch.setattr(settings, "TWO_STAGE_CONCURRENCY", 2)

    node = SimpleNamespace(code="SP-01", module="直线运动", name="位移与速度")
    result = vision_parser.parse_exam_images(
        [photo], "senior", "physics", [node], "两段式测试卷", 100.0, model_override="fake-vl"
    )
    assert result.parser_provider.startswith("vlm-two-stage:fake-vl")
    assert "+local-ocr" in result.parser_provider
    assert len(result.questions) == 2
    assert len(calls) == 2
    assert all("SymPy 算式核验结果：True" in c["prompt"] for c in calls)
    assert all("12+3=15" in c["prompt"] for c in calls)
    assert all("第 1 页" in c["prompt"] for c in calls)
    assert any(t.startswith("exam-block") for t in threads)
    assert result.questions[0].box == blocks[0]["box"]
    assert result.questions[1].box == blocks[1]["box"]
    assert result.total_max == 10.0 and result.total_obtained == 10.0
    assert all(q.page == 1 and q.knowledge_codes == ["SP-01"] for q in result.questions)


def test_two_stage_switch_off_falls_back_to_whole_page_vlm(tmp_path: Path, monkeypatch):
    photo = tmp_path / "page.jpg"
    _make_exam_photo(photo)
    calls: list[dict] = []

    class _Completions:
        def create(self, **kwargs):
            calls.append({"model": kwargs.get("model")})
            data = {
                "total_obtained": 5.0,
                "total_max": 5.0,
                "summary": "整卷解析",
                "questions": [
                    {
                        "question_no": "1",
                        "question_type": "choice",
                        "stem_latex": "题干",
                        "student_answer_summary": "答对",
                        "max_score": 5.0,
                        "obtained_score": 5.0,
                        "rubric": [{"name": "答案", "points": 5.0, "status": "hit", "evidence": "正确", "confidence": 0.9}],
                        "is_correct": True,
                        "error_type": None,
                        "ai_analysis": "ok",
                        "confidence": 0.9,
                        "knowledge_codes": ["SP-01"],
                        "page": 1,
                        "box": [30, 40, 960, 200],
                    }
                ],
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(data, ensure_ascii=False)))]
            )

    class _Chat:
        completions = _Completions()

    class FakeOpenAI:
        def __init__(self, *args, **kwargs):
            self.chat = _Chat()

    monkeypatch.setattr(vision_parser, "OpenAI", FakeOpenAI)
    settings = vision_parser.get_settings()
    monkeypatch.setattr(settings, "VISION_API_KEY", "test-key")
    monkeypatch.setattr(settings, "VISION_FALLBACK_DEMO", False)
    monkeypatch.setattr(settings, "TWO_STAGE_PARSE", False)
    node = SimpleNamespace(code="SP-01", module="直线运动", name="位移与速度")
    result = vision_parser.parse_exam_images([photo], "senior", "physics", [node], "整卷测试", 100.0)
    assert result.parser_provider.startswith("vlm:")
    assert len(calls) == 1
    assert len(result.questions) == 1
    assert result.questions[0].box == [30, 40, 960, 200]


def test_ocr_sidecar_http_integration_with_ocr_bridge(tmp_path: Path, monkeypatch):
    import uvicorn

    sidecar_path = Path(__file__).resolve().parents[2] / "ocr-sidecar" / "app.py"
    spec = importlib.util.spec_from_file_location("lixi_ocr_sidecar_app", sidecar_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    monkeypatch.setenv("OCR_SIDECAR_DEV_MOCK", "1")
    monkeypatch.setenv("OCR_SIDECAR_MOCK_TEXT", "12+3=15")
    config = uvicorn.Config(module.app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 8
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as resp:
                    if json.loads(resp.read().decode()).get("status") == "ok":
                        break
            except Exception:
                time.sleep(0.1)
        else:
            pytest.fail("ocr-sidecar 未能在 8 秒内启动")

        photo = tmp_path / "crop.jpg"
        _make_exam_photo(photo)
        settings = vision_parser.get_settings()
        monkeypatch.setattr(settings, "LOCAL_OCR_URL", f"http://127.0.0.1:{port}/recognize")
        monkeypatch.setattr(settings, "LOCAL_OCR_PROVIDER", "auto")
        res = recognize_crop_local(photo, box=[40, 50, 920, 180], timeout=5.0)
        assert res is not None
        assert res["text"] == "12+3=15"
        assert res["provider"] == "dev-mock"
        assert res["confidence"] >= 0.9
        # Dual-channel: bridge OCR output -> SymPy arithmetic verification -> deterministic pass
        assert vision_parser.sympy_verify_arithmetic(res["text"]) is True
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_partial_confirm_scope_for_cross_student_review(client):
    """Enter-confirm in the cross-student desk verifies only the active question, not the whole paper."""
    r = client.post(
        "/api/v1/auth/register",
        json={"phone_or_email": "cross-teacher", "full_name": "张老师", "password": "Password123!", "role": "teacher"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    teacher = {"Authorization": f"Bearer {token}", "X-Portal": "teacher"}
    cls = client.get("/api/v1/classrooms", headers=teacher).json()[0]
    st = client.post("/api/v1/students", headers=teacher, json={"name": "同题甲", "classroom_id": cls["id"]}).json()
    sub = client.post(
        "/api/v1/submissions/upload",
        headers=teacher,
        data={"student_id": st["id"], "subject": "physics", "title": "整班同题测试", "demo_mode": "true"},
    ).json()
    assert sub["status"] == "review_needed"
    qs = sub["questions"]
    assert len(qs) >= 2
    payload = {
        "confirm": True,
        "confirm_question_ids": [qs[0]["id"]],
        "questions": [
            {
                "id": q["id"],
                "obtained_score": (q["max_score"] - 1 if i == 0 else q["obtained_score"]),
                "max_score": q["max_score"],
                "is_correct": False,
                "error_type": q.get("error_type") or "计算失误",
                "ai_analysis": q.get("ai_analysis"),
                "knowledge_node_ids": q.get("knowledge_node_ids") or [],
            }
            for i, q in enumerate(qs)
        ],
    }
    out = client.put(f"/api/v1/submissions/{sub['id']}/review", headers=teacher, json=payload).json()
    assert out["questions"][0]["teacher_verified"] is True
    assert out["questions"][1]["teacher_verified"] is False
    assert out["status"] != "confirmed"
    # Completing the remaining question confirms the submission
    payload2 = {
        "confirm": True,
        "confirm_question_ids": [q["id"] for q in qs[1:]],
        "questions": [
            {
                "id": q["id"],
                "obtained_score": q["obtained_score"],
                "max_score": q["max_score"],
                "is_correct": q["obtained_score"] >= q["max_score"] * 0.99,
                "error_type": q.get("error_type"),
                "ai_analysis": q.get("ai_analysis"),
                "knowledge_node_ids": q.get("knowledge_node_ids") or [],
            }
            for q in out["questions"]
        ],
    }
    out2 = client.put(f"/api/v1/submissions/{sub['id']}/review", headers=teacher, json=payload2).json()
    assert all(q["teacher_verified"] for q in out2["questions"])
    assert out2["status"] == "confirmed"