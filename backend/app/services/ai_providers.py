"""Curated OpenAI-compatible AI provider registry, safe runtime resolution, and live /models discovery."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    base_url: str
    default_model: str
    suggested_models: tuple[str, ...]
    env_key_names: tuple[str, ...]
    supports_vision: bool = True
    note: str = ""


BUILTIN_PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="dashscope",
        name="阿里云百炼（通义千问）",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        default_model="qwen3-vl-plus",
        suggested_models=(
            "qwen3-vl-plus",
            "qwen-vl-max",
            "qwen-vl-plus",
            "qwen2.5-vl-72b-instruct",
            "qwen2.5-vl-7b-instruct",
            "qvq-max",
        ),
        env_key_names=("DASHSCOPE_API_KEY",),
        supports_vision=True,
        note="推荐用于中文理科试卷识图与公式解析",
    ),
    ProviderSpec(
        id="zhipu",
        name="智谱 AI（GLM-4V）",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        default_model="glm-4.5v",
        suggested_models=(
            "glm-4.5v",
            "glm-4v-plus-0111",
            "glm-4v-plus",
            "glm-4v-flash",
            "glm-4.5",
        ),
        env_key_names=("ZHIPU_API_KEY", "BIGMODEL_API_KEY"),
        supports_vision=True,
        note="支持多模态识图、手写题干识别与步骤推理",
    ),
    ProviderSpec(
        id="siliconflow",
        name="硅基流动（SiliconFlow）",
        base_url="https://api.siliconflow.cn/v1",
        default_model="Qwen/Qwen2.5-VL-72B-Instruct",
        suggested_models=(
            "Qwen/Qwen2.5-VL-72B-Instruct",
            "Qwen/Qwen2.5-VL-32B-Instruct",
            "Pro/Qwen/Qwen2.5-VL-7B-Instruct",
            "deepseek-ai/DeepSeek-V3",
            "deepseek-ai/DeepSeek-R1",
        ),
        env_key_names=("SILICONFLOW_API_KEY",),
        supports_vision=True,
        note="聚合多款开源视觉与理科推理模型",
    ),
    ProviderSpec(
        id="volcengine",
        name="火山方舟（豆包视觉）",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        default_model="doubao-1-5-vision-pro-32k-250115",
        suggested_models=(
            "doubao-1-5-vision-pro-32k-250115",
            "doubao-1-5-thinking-vision-pro-250428",
            "doubao-1-5-pro-32k-250115",
        ),
        env_key_names=("ARK_API_KEY", "VOLCENGINE_API_KEY"),
        supports_vision=True,
        note="字节火山引擎多模态视觉与推理接口",
    ),
    ProviderSpec(
        id="moonshot",
        name="月之暗面（Kimi）",
        base_url="https://api.moonshot.cn/v1",
        default_model="moonshot-v1-32k-vision-preview",
        suggested_models=(
            "moonshot-v1-32k-vision-preview",
            "moonshot-v1-8k-vision-preview",
            "kimi-k2-0711-preview",
        ),
        env_key_names=("MOONSHOT_API_KEY",),
        supports_vision=True,
        note="长上下文图像识别与解析",
    ),
    ProviderSpec(
        id="deepseek",
        name="DeepSeek（深度求索）",
        base_url="https://api.deepseek.com/v1",
        default_model="deepseek-chat",
        suggested_models=(
            "deepseek-chat",
            "deepseek-reasoner",
        ),
        env_key_names=("DEEPSEEK_API_KEY",),
        supports_vision=False,
        note="擅长变式出题、解析与推理（纯文本，拍卷需搭配本地 OCR）",
    ),
    ProviderSpec(
        id="gemini",
        name="Google Gemini（OpenAI 兼容）",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_model="gemini-2.5-flash",
        suggested_models=(
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.0-flash",
        ),
        env_key_names=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        supports_vision=True,
        note="多模态理科公式与长卷识别能力强",
    ),
    ProviderSpec(
        id="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4.1",
        suggested_models=(
            "gpt-4.1",
            "gpt-4.1-mini",
            "gpt-4o",
            "gpt-4o-mini",
        ),
        env_key_names=("OPENAI_API_KEY",),
        supports_vision=True,
        note="国际标准 OpenAI 多模态接口",
    ),
    ProviderSpec(
        id="openrouter",
        name="OpenRouter（多模型聚合）",
        base_url="https://openrouter.ai/api/v1",
        default_model="google/gemini-2.5-flash",
        suggested_models=(
            "google/gemini-2.5-flash",
            "qwen/qwen2.5-vl-72b-instruct",
            "openai/gpt-4.1-mini",
            "openai/gpt-4o",
            "anthropic/claude-sonnet-4",
        ),
        env_key_names=("OPENROUTER_API_KEY",),
        supports_vision=True,
        note="单一 Key 聚合调用多家视觉与推理模型",
    ),
)

ALL_PROVIDER_ENV_KEYS: tuple[str, ...] = tuple(
    key for spec in BUILTIN_PROVIDERS for key in spec.env_key_names
)

_NON_CHAT_RE = re.compile(
    r"(?:embed|rerank|whisper|tts|dall-e|moderation|bge-|wanx|cosyvoice|paraformer|"
    r"sambert|flux|stable-diffusion|kolors|speech|audio-preview|realtime|transcribe|imagen|veo)",
    re.IGNORECASE,
)
_VISION_MODEL_RE = re.compile(
    r"(?:vl|vision|qvq|4o|4\.1|4\.5v|gemini|pixtral|llava|internvl|minicpm-v|omni|"
    r"claude-3|claude-4|claude-sonnet|claude-opus|doubao-.*vision|glm-4v|glm-4\.5v)",
    re.IGNORECASE,
)


def _norm_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/")


def list_providers() -> list[ProviderSpec]:
    """Return built-in providers plus a server-configured custom entry when VISION_BASE_URL is private/custom."""
    settings = get_settings()
    env_url = _norm_url(settings.VISION_BASE_URL)
    items = list(BUILTIN_PROVIDERS)
    builtin_urls = {_norm_url(p.base_url) for p in BUILTIN_PROVIDERS}
    if env_url and env_url not in builtin_urls:
        env_model = (settings.VISION_MODEL or "").strip() or "custom-model"
        items.insert(
            0,
            ProviderSpec(
                id="env_custom",
                name="服务器自定义 / 私有化接口",
                base_url=env_url,
                default_model=env_model,
                suggested_models=(env_model,),
                env_key_names=("VISION_API_KEY",),
                supports_vision=True,
                note="使用后端环境变量 / recognition.env 中配置的专属接口",
            ),
        )
    return items


def match_provider(base_url: str | None) -> ProviderSpec | None:
    norm = _norm_url(base_url)
    if not norm:
        return None
    for spec in list_providers():
        if _norm_url(spec.base_url) == norm:
            return spec
    return None


def get_provider_by_id(provider_id: str | None) -> ProviderSpec | None:
    pid = (provider_id or "").strip()
    if not pid:
        return None
    for spec in list_providers():
        if spec.id == pid:
            return spec
    return None


def resolve_provider_api_key(spec: ProviderSpec | None, base_url: str) -> str:
    """Resolve the API key that belongs strictly to ``spec`` / ``base_url`` without leaking keys across providers."""
    settings = get_settings()
    if spec is not None:
        for env_name in spec.env_key_names:
            val = (os.environ.get(env_name) or "").strip()
            if val:
                return val
    if _norm_url(base_url) and _norm_url(base_url) == _norm_url(settings.VISION_BASE_URL):
        return (settings.VISION_API_KEY or "").strip()
    return ""


def serialize_providers() -> list[dict[str, Any]]:
    out = []
    for spec in list_providers():
        api_key = resolve_provider_api_key(spec, spec.base_url)
        out.append(
            {
                "id": spec.id,
                "name": spec.name,
                "base_url": spec.base_url,
                "default_model": spec.default_model,
                "suggested_models": list(spec.suggested_models),
                "has_api_key": bool(api_key),
                "key_env_hint": spec.env_key_names[0] if spec.env_key_names else "VISION_API_KEY",
                "supports_vision": spec.supports_vision,
                "note": spec.note,
            }
        )
    return out


def validate_provider_selection(
    provider_id: str | None = None,
    base_url: str | None = None,
) -> tuple[ProviderSpec, str]:
    """Validate selection against curated official providers or server-configured VISION_BASE_URL (SSRF-safe)."""
    settings = get_settings()
    if provider_id:
        spec = get_provider_by_id(provider_id)
        if spec is None:
            raise ValueError("未知的模型供应商")
        if base_url and _norm_url(base_url) != _norm_url(spec.base_url):
            raise ValueError("供应商与服务地址不匹配")
        return spec, spec.base_url

    norm = _norm_url(base_url) or _norm_url(settings.VISION_BASE_URL)
    spec = match_provider(norm)
    if spec is None:
        raise ValueError("仅支持选择内置模型供应商或服务器配置的接口地址")
    return spec, spec.base_url


def resolve_provider_runtime(
    base_url_override: str | None = None,
    model_override: str | None = None,
    provider_id: str | None = None,
) -> tuple[str, str, str, str]:
    """Return safe (provider_id, base_url, api_key, model) for Vision/LLM execution."""
    settings = get_settings()
    spec: ProviderSpec | None = None
    if provider_id:
        spec = get_provider_by_id(provider_id)
    if spec is None and base_url_override:
        spec = match_provider(base_url_override)
    if spec is None:
        spec = match_provider(settings.VISION_BASE_URL)
    base_url = spec.base_url if spec else _norm_url(settings.VISION_BASE_URL)
    api_key = resolve_provider_api_key(spec, base_url)
    model = (model_override or (spec.default_model if spec and _norm_url(base_url) != _norm_url(settings.VISION_BASE_URL) else settings.VISION_MODEL) or settings.VISION_MODEL).strip()
    return (spec.id if spec else "env_custom", base_url, api_key, model)


def is_vision_model(model_id: str, provider_supports_vision: bool = True) -> bool:
    if not provider_supports_vision:
        return False
    return bool(_VISION_MODEL_RE.search(model_id or ""))


def _build_model_entries(
    ids: list[str],
    spec: ProviderSpec,
    *,
    current_model: str | None = None,
) -> list[dict[str, Any]]:
    recommended_set = set(spec.suggested_models)
    seen: set[str] = set()
    clean_ids: list[str] = []
    for raw in ids:
        mid = str(raw or "").strip()
        if mid.startswith("models/"):
            mid = mid[len("models/") :]
        if not mid or mid in seen:
            continue
        if _NON_CHAT_RE.search(mid) and mid != (current_model or "").strip():
            continue
        seen.add(mid)
        clean_ids.append(mid)
    if current_model and current_model.strip() and current_model.strip() not in seen:
        clean_ids.insert(0, current_model.strip())

    entries = [
        {
            "id": mid,
            "label": mid,
            "vision": is_vision_model(mid, spec.supports_vision),
            "recommended": mid in recommended_set,
        }
        for mid in clean_ids
    ]
    rec_order = {m: i for i, m in enumerate(spec.suggested_models)}
    entries.sort(
        key=lambda m: (
            0 if (m["recommended"] and m["vision"]) else 1 if m["recommended"] else 2 if m["vision"] else 3,
            rec_order.get(m["id"], 9999),
            m["id"].lower(),
        )
    )
    return entries


def fetch_available_models(
    provider_id: str | None = None,
    base_url_override: str | None = None,
    *,
    current_model: str | None = None,
) -> dict[str, Any]:
    """Query OpenAI-compatible GET /models for the selected whitelisted provider, falling back cleanly to presets."""
    spec, base_url = validate_provider_selection(provider_id=provider_id, base_url=base_url_override)
    api_key = resolve_provider_api_key(spec, base_url)
    fallback_models = _build_model_entries(list(spec.suggested_models), spec, current_model=current_model)

    if not api_key:
        hint = spec.env_key_names[0] if spec.env_key_names else "VISION_API_KEY"
        return {
            "provider_id": spec.id,
            "provider_name": spec.name,
            "base_url": base_url,
            "source": "preset",
            "has_api_key": False,
            "models": fallback_models,
            "message": f"未检测到该供应商 API Key（可配置 {hint}），当前展示推荐模型列表",
        }

    try:
        resp = httpx.get(
            f"{base_url.rstrip('/')}/models",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
            timeout=10.0,
            follow_redirects=False,
        )
        if resp.status_code != 200:
            return {
                "provider_id": spec.id,
                "provider_name": spec.name,
                "base_url": base_url,
                "source": "preset",
                "has_api_key": True,
                "models": fallback_models,
                "message": f"接口返回状态 {resp.status_code}，已回退展示推荐模型列表",
            }
        body = resp.json()
        raw_list = body.get("data") if isinstance(body, dict) else body
        if not isinstance(raw_list, list) and isinstance(body, dict):
            raw_list = body.get("models")
        live_ids: list[str] = []
        if isinstance(raw_list, list):
            for item in raw_list:
                if isinstance(item, str):
                    live_ids.append(item)
                elif isinstance(item, dict):
                    mid = item.get("id") or item.get("name")
                    if mid:
                        live_ids.append(str(mid))
        entries = _build_model_entries(live_ids, spec, current_model=current_model)
        if not entries:
            return {
                "provider_id": spec.id,
                "provider_name": spec.name,
                "base_url": base_url,
                "source": "preset",
                "has_api_key": True,
                "models": fallback_models,
                "message": "服务端未返回可用模型，已展示推荐模型列表",
            }
        return {
            "provider_id": spec.id,
            "provider_name": spec.name,
            "base_url": base_url,
            "source": "live",
            "has_api_key": True,
            "models": entries,
            "message": f"已实时拉取 {len(entries)} 个可用模型（推荐视觉模型已置顶）",
        }
    except Exception as exc:
        return {
            "provider_id": spec.id,
            "provider_name": spec.name,
            "base_url": base_url,
            "source": "preset",
            "has_api_key": True,
            "models": fallback_models,
            "message": f"实时拉取模型列表超时或不可达（{type(exc).__name__}），已展示推荐模型列表",
        }
