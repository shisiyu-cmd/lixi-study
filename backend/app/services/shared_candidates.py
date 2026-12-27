"""Optional server cache. Desktop uses only process-local storage."""
import json
from functools import lru_cache
from hashlib import sha256

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

from app.core.config import get_settings


@lru_cache(maxsize=1)
def _connection(url):
    from redis import Redis

    return Redis.from_url(url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)


def connection():
    url = get_settings().REDIS_URL.strip()
    return _connection(url) if url else None


def _key(kind, value):
    scope = sha256(json.dumps(value, ensure_ascii=True).encode()).hexdigest()
    return f"lixi:v1:{kind}:{scope}"


def save(candidates, ttl):
    try:
        pipeline = connection().pipeline()
        for item in candidates:
            pipeline.setex(_key("candidate", item.candidate_id), ttl, json.dumps(jsonable_encoder(item)))
        pipeline.execute()
    except Exception as exc:
        raise HTTPException(503, "暂时无法保存换题候选，请稍后重试") from exc


def read(candidate_id, operation):
    try:
        client = connection()
        if operation:
            receipt = client.get(_key("operation", operation))
            if receipt:
                return json.loads(receipt), None
        raw = client.get(_key("candidate", candidate_id))
        return None, json.loads(raw) if raw else None
    except Exception as exc:
        raise HTTPException(503, "换题缓存暂不可用，请稍后重试") from exc


def finish(candidate_id, operation, receipt, ttl):
    # The revision check in the database protects against concurrent application.
    # A cache outage after the database commit must not report a failed save.
    try:
        pipeline = connection().pipeline()
        pipeline.delete(_key("candidate", candidate_id))
        if operation:
            pipeline.setex(_key("operation", operation), ttl, json.dumps(jsonable_encoder(receipt)))
        pipeline.execute()
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Candidate receipt cache unavailable after commit")
