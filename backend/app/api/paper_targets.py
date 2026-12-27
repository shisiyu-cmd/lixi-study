"""Apply the same subject, roster and class assignment rules to new and saved papers."""
from fastapi import HTTPException

from app.api.deps import allowed
from app.models.entities import Student
from app.models.learning import Assignment


def recipients(db, ctx, master, body):
    tenant, mem = ctx
    if (
        body.scope == "classroom"
        and mem.role != "owner"
        and not db.query(Assignment)
        .filter_by(
            teacher_id=mem.user_id,
            tenant_id=tenant.id,
            scope="classroom",
            target_id=body.target,
            subject=master.subject,
        )
        .first()
    ):
        raise HTTPException(403, "未获该班级学科授权")
    members = (
        db.query(Student)
        .filter(
            allowed(db, mem, master.subject),
            Student.stage == master.stage,
            (Student.id if body.scope == "student" else Student.classroom_id) == body.target,
        )
        .order_by(Student.id)
        .all()
    )
    if not members:
        raise HTTPException(403, "请选择有权限且学段匹配的在读学生")
    return members
