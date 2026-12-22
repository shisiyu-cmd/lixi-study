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


COLUMN_MIGRATIONS = {
    "knowledge_cards": _KNOWLEDGE_CARD_MIGRATIONS,
    "mistake_review_queue": _REVIEW_QUEUE_MIGRATIONS,
    **{name: {"revision": "INTEGER NOT NULL DEFAULT 1"} for name in _REVISION_TABLES},
}
