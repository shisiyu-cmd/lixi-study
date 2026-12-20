# 理析学情 · 本地 OCR / 公式识别 Sidecar

私有化部署或低 API 成本场景下，为理析学情提供本地填空/客观题 OCR 双通道核验能力。独立轻量 FastAPI 服务，零改动接入后端 `backend/app/services/ocr_bridge.py`。

## 接口

在 Sidecar 进程与后端配置相同的 LOCAL_OCR_TOKEN，重启两端后 /recognize 要求 Bearer 认证。未配置时兼容本机匿名调用，建议仅绑定回环地址。探活接口不需要令牌。

- `GET /health` → `{"status": "ok", "available": ["rapidocr"]}`
- `POST /recognize`
  ```json
  {
    "image_base64": "<整页或裁剪图片 base64>",
    "box": [x1, y1, x2, y2],
    "provider": "rapidocr"
  }
  ```
  `box` 为归一化坐标（0–1000），服务端自动裁剪；返回：
  ```json
  {"text": "12+3=15", "latex": "", "confidence": 0.91, "provider": "rapidocr", "lines": [...]}
  ```

## 启动方式

### Docker（推荐）

```powershell
cd ocr-sidecar
docker build -t lixi-ocr-sidecar .
docker run --rm -p 127.0.0.1:9100:9100 -e LOCAL_OCR_TOKEN lixi-ocr-sidecar
```

### 本地 Python

```powershell
cd ocr-sidecar
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 9100
```

默认使用 `RapidOCR`（轻量 ONNX，CPU 可运行）。如需公式识别，可安装 `pix2text` 并设置 `provider: "pix2text"` 或 `"auto"`（先 RapidOCR，失败自动回退 Pix2Text）。

## 对接后端

在 `backend/.env` 中加入（不要提交真实密钥）：

```env
LOCAL_OCR_URL=http://127.0.0.1:9100/recognize
LOCAL_OCR_PROVIDER=rapidocr
```

随后 `vision_parser.py` 两段式解析会对每个版面题块调用 `recognize_crop_local`，对客观/短填空执行 OCR + SymPy 双通道交叉核验，并在最终 `ai_analysis` / 置信度中体现。

## 无引擎环境的联调 Mock

仅用于开发/自动化测试，不用于生产：

```powershell
$env:OCR_SIDECAR_DEV_MOCK = "1"
$env:OCR_SIDECAR_MOCK_TEXT = "12+3=15"
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 9100
```

此时 `/health` 会显示 `dev-mock`，`/recognize` 返回固定文本，可与 `ocr_bridge.py` 完成端到端连通性验证。