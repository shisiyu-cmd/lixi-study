"""Compatibility router facade.

The former monolithic ``routes.py`` has been split by domain into:
``auth.py``, ``system.py``, ``classrooms.py``, ``submissions.py`` and ``analytics.py``.
Shared helpers live in ``common.py`` and are re-exported here for backwards compatibility.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.classrooms import router as classrooms_router
from app.api.common import (  # noqa: F401
    _build_user_profile,
    _parse_or_error,
    _serialize_submission,
    parse_exam_images,
    reserve_vision,
)
from app.api.submissions import router as submissions_router
from app.api.system import router as system_router

router = APIRouter()
for _sub_router in (auth_router, system_router, classrooms_router, submissions_router, analytics_router):
    router.include_router(_sub_router)
