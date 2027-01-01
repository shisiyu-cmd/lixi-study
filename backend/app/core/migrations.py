"""Additive schema changes used by both pre-upgrade snapshots and database startup.

Keep this module free of engine/settings initialization for the desktop launcher.
"""

_KNOWLEDGE_CARD_MIGRATIONS = {
    "textbook_tree_path": "TEXT NOT NULL DEFAULT ''",
    "worked_examples": "TEXT NOT NULL DEFAULT '[]'",
    "confusion_table": "TEXT NOT NULL DEFAULT '[]'",
}

_REVISION_TABLES = ("generated_papers", "teacher_paper_drafts")

_REVIEW_QUEUE_MIGRATIONS = {
    "stability": "REAL",
    "difficulty": "REAL",
    "last_reviewed": "DATE",
    "lapses": "INTEGER NOT NULL DEFAULT 0",
}

_QUESTION_RECORD_MIGRATIONS = {
    "family_id": "TEXT",
    "slot_id": "TEXT",
    "hint_used": "INTEGER NOT NULL DEFAULT 0",
    "grading_meta": "TEXT",
}

_TENANT_MIGRATIONS = {
    "ai_execution_mode": "TEXT NOT NULL DEFAULT 'agent_first'",
    "preferred_agent": "TEXT NOT NULL DEFAULT 'antigravity'",
    "vision_agent": "TEXT",
    "reasoning_agent": "TEXT",
}

_CHECKPOINT_MIGRATIONS = {
    "checkpoint_version": "INTEGER NOT NULL DEFAULT 1",
    "is_deleted": "INTEGER NOT NULL DEFAULT 0",
    "version_enforced": "INTEGER NOT NULL DEFAULT 0",
    "last_operation_id": "TEXT NOT NULL DEFAULT ''",
}


_POSTGRES_DDL_OVERRIDES: dict[tuple[str, str], str] = {
    ("question_records", "hint_used"): "BOOLEAN NOT NULL DEFAULT FALSE",
    ("question_records", "grading_meta"): "JSONB",
    ("workspace_checkpoints", "is_deleted"): "BOOLEAN NOT NULL DEFAULT FALSE",
    ("workspace_checkpoints", "version_enforced"): "BOOLEAN NOT NULL DEFAULT FALSE",
}


def resolve_column_ddl(table: str, column: str, default_ddl: str, dialect_name: str | None = None) -> str:
    """Return dialect-appropriate DDL (e.g. PostgreSQL BOOLEAN vs SQLite INTEGER for boolean columns)."""
    if (dialect_name or "").lower().startswith("postgres"):
        return _POSTGRES_DDL_OVERRIDES.get((table, column), default_ddl)
    return default_ddl


COLUMN_MIGRATIONS = {
    "tenants": _TENANT_MIGRATIONS,
    "knowledge_cards": _KNOWLEDGE_CARD_MIGRATIONS,
    "mistake_review_queue": _REVIEW_QUEUE_MIGRATIONS,
    "question_records": _QUESTION_RECORD_MIGRATIONS,
    "workspace_checkpoints": _CHECKPOINT_MIGRATIONS,
    **{
        name: {
            "revision": "INTEGER NOT NULL DEFAULT 1",
            "manifest_version": "TEXT",
        }
        for name in _REVISION_TABLES
    },
}
