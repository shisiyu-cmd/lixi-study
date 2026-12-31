import io
import json
import zipfile
from fastapi.encoders import jsonable_encoder
import secrets
from datetime import datetime, timedelta, date, timezone
from typing import Literal

import qrcode
from PIL import Image
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload
from openpyxl import load_workbook

from app.api.deps import (
    allowed,
    assert_student_access,
    enable_login,
    family_ids,
    get_current_user,
    owner,
    readable_submission,
)
from app.api.roster import add_student, guardians
from app.api.common import _build_user_profile, _serialize_submission, lock_submission
from app.services.diagnosis.mastery import recompute_student_mastery, _is_countable_submission
from app.services.fsrs import Rating, estimate_mistake_fsrs, schedule_mistake_review
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import (
    QuestionKnowledgeLink,
    Classroom,
    Exam,
    ExamSubmission,
    QuestionRecord,
    Student,
    StudentParentLink,
    TenantMembership,
    User,
)
from app.models.learning import (
    Paper,
    RetryLog,
    Appeal,
    Assignment,
    Closure,
    Enrollment,
    Event,
    Identity,
    Review,
    Share,
)
from app.schemas.schemas import StudentCreate, SubjectType

router = APIRouter(prefix="/api/v1")
tenant_header = Header(None, alias="X-Tenant-Id")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StudyLogin(BaseModel):
    sid: str
    pin: str = Field(pattern=r"^[0-9]{6}$")


def validate_pin(db, payload):
    identity = db.get(Identity, payload.sid.strip().upper())
    if identity and identity.locked_until and identity.locked_until > now():
        raise HTTPException(429, "请稍后再试")
    if not identity or not identity.pin_hash or not verify_password(payload.pin, identity.pin_hash):
        if identity and identity.pin_hash:
            identity.failures += 1
            if identity.failures >= 5:
                identity.locked_until = now() + timedelta(minutes=10)
                identity.failures = 0
            db.commit()
        raise HTTPException(401, "SID 或学习码错误")
    identity.failures = 0
    identity.locked_until = None
    return identity


@router.post("/auth/study")
def study(payload: StudyLogin, db: Session = Depends(get_db)):
    identity = validate_pin(db, payload)
    db.commit()
    user = db.get(User, identity.user_id)
    return dict(
        access_token=create_access_token(str(user.id), {"version": identity.version}),
        user=_build_user_profile(db, user),
    )


class Independent(StudyLogin):
    phone_or_email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=8, max_length=72)


@router.post("/auth/independent")
def independent(payload: Independent, db: Session = Depends(get_db)):
    identity = validate_pin(db, payload)
    user = db.get(User, identity.user_id)
    account = payload.phone_or_email.strip()
    if (
        not user.phone_or_email.startswith("managed-")
        or account.startswith("managed-")
        or db.query(User).filter_by(phone_or_email=account).first()
    ):
        raise HTTPException(409, "该档案或账号已经绑定")
    user.phone_or_email = account
    user.hashed_password = hash_password(payload.password)
    db.commit()
    return study(payload, db)


def managed(db, user, st_id, tid):
    st, role = assert_student_access(db, user, st_id, tid, write=True)
    row = db.get(Enrollment, st.id)
    if role == "teacher":
        mem = db.query(TenantMembership).filter_by(tenant_id=st.tenant_id, user_id=user.id).one()
        if mem.role == "owner" and db.query(Enrollment).filter_by(sid=row.sid).count() == 1:
            return row
    if role == "parent" and row.identity.primary_guardian == user.id:
        return row
    raise HTTPException(403, "请联系主监护人或原空间管理员")


class Pin(BaseModel):
    pin: str = Field(pattern=r"^[0-9]{6}$")


@router.put("/students/{st_id}/pin")
def reset_pin(
    st_id: int,
    payload: Pin,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    row = managed(db, user, st_id, tid)
    enable_login(db, row.identity, row.student, payload.pin)
    db.commit()
    return {"sid": row.sid}


@router.get("/students/{st_id}/qr")
def qr(
    st_id: int, user=Depends(get_current_user), tid: int | None = tenant_header, db: Session = Depends(get_db)
):
    assert_student_access(db, user, st_id, tid)
    buf = io.BytesIO()
    qrcode.make(db.get(Enrollment, st_id).sid).save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")


class Change(BaseModel):
    status: Literal["active", "paused", "removed", "graduated"]
    classroom_id: int | None = None


@router.put("/students/{st_id}/enrollment")
def update(st_id: int, payload: Change, ctx=Depends(owner), db: Session = Depends(get_db)):
    st = db.query(Student).filter_by(id=st_id, tenant_id=ctx[0].id).first()
    if not st:
        raise HTTPException(404, "档案不存在")
    row = db.get(Enrollment, st.id)
    db.add(
        Event(
            actor=ctx[1].user_id,
            kind="enrollment",
            data=dict(
                student=st.id,
                previous_class=st.classroom_id,
                previous_status=row.status,
                **payload.model_dump(),
            ),
        )
    )
    if payload.classroom_id is not None:
        cls = db.query(Classroom).filter_by(id=payload.classroom_id, tenant_id=st.tenant_id).first()
        if not cls:
            raise HTTPException(404, "目标班级不存在")
        st.classroom_id, st.stage, st.grade_label = cls.id, cls.stage, cls.grade_label
    row.status = payload.status
    db.commit()
    return payload


@router.post("/classrooms/{cid}/promote")
def promote(cid: int, ctx=Depends(owner), db: Session = Depends(get_db)):
    cls = db.query(Classroom).filter_by(id=cid, tenant_id=ctx[0].id).first()
    grades = {
        "初一": "初二",
        "初二": "初三",
        "七年级": "八年级",
        "八年级": "九年级",
        "高一": "高二",
        "高二": "高三",
    }
    if not cls or cls.grade_label not in grades:
        raise HTTPException(409, "毕业班或自定义年级请使用转班")
    cls.grade_label = grades[cls.grade_label]
    for student in db.query(Student).filter(allowed(db, ctx[1]), Student.classroom_id == cid):
        student.grade_label = cls.grade_label
    db.commit()
    return {"grade": cls.grade_label}


@router.post("/classrooms/{cid}/import")
def import_roster(cid: int, file: UploadFile = File(...), ctx=Depends(owner), db: Session = Depends(get_db)):
    cls = db.query(Classroom).filter_by(id=cid, tenant_id=ctx[0].id).first()
    if not cls or (file.size or 0) > 5_000_000:
        raise HTTPException(422, "班级或文件无效")
    try:
        book = load_workbook(file.file, read_only=True, data_only=True)
        rows = list(book.active.iter_rows(max_col=2, max_row=1002, values_only=True))
        book.close()
    except Exception:
        raise HTTPException(422, "请上传有效的 xlsx 表格")
    data = [(str(n).strip(), str(no).strip() if no is not None else None) for n, no in rows[1:] if n]
    if rows[0] != ("姓名", "学号") or not 1 <= len(data) <= 1000 or len(rows) > 1001:
        raise HTTPException(422, "前两列应为姓名、学号，每次 1 至 1000 人")
    for name, no in data:
        add_student(
            db,
            ctx[0],
            StudentCreate(
                name=name, student_no=no, stage=cls.stage, classroom_id=cid, grade_label=cls.grade_label
            ),
        )
    db.commit()
    return {"count": len(data)}


class Assign(BaseModel):
    account: str
    scope: Literal["classroom", "student"]
    target_id: int
    subjects: set[SubjectType]


@router.put("/assignments")
def assign(payload: Assign, ctx=Depends(owner), db: Session = Depends(get_db)):
    target = Classroom if payload.scope == "classroom" else Student
    teacher = (
        db.query(User).filter_by(phone_or_email=payload.account.strip(), default_portal="teacher").first()
    )
    if not teacher or not db.query(target).filter_by(tenant_id=ctx[0].id, id=payload.target_id).first():
        raise HTTPException(404, "老师或授权对象不存在")
    mem = db.query(TenantMembership).filter_by(user_id=teacher.id, tenant_id=ctx[0].id).first()
    if mem and mem.role == "owner":
        raise HTTPException(409, "空间管理员已有全部任教权限")
    if not mem:
        mem = TenantMembership(tenant_id=ctx[0].id, user_id=teacher.id)
        db.add(mem)
    mem.role = "teacher"
    key = dict(tenant_id=ctx[0].id, teacher_id=teacher.id, scope=payload.scope, target_id=payload.target_id)
    db.query(Assignment).filter_by(**key).delete()
    for subject in payload.subjects:
        db.add(Assignment(**key, subject=subject))
    db.flush()
    if not db.query(Assignment).filter_by(teacher_id=teacher.id, tenant_id=ctx[0].id).first():
        mem.role = "parent"
        from app.models.learning import AgentToken

        db.query(AgentToken).filter(
            AgentToken.tenant_id == ctx[0].id,
            AgentToken.user_id == teacher.id,
            AgentToken.revoked.is_(False),
        ).update({"revoked": True}, synchronize_session=False)
    from app.services.audit import record_audit

    record_audit(
        db,
        ctx[0].id,
        ctx[1].user_id,
        "assignment.update",
        payload.scope,
        payload.target_id,
        {"teacher_id": teacher.id, "subjects": list(payload.subjects)},
    )
    db.commit()
    return payload


@router.post("/family/merge/{keep}/{other}")
def merge(keep: int, other: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    a, b = (db.get(Enrollment, i) for i in (keep, other))
    if not a or not b or not all(x.identity.primary_guardian == user.id for x in (a, b)):
        raise HTTPException(403, "需同时为两个档案的主监护人")
    if a.sid == b.sid or a.student.name != b.student.name or a.student.grade_label != b.student.grade_label:
        raise HTTPException(409, "只支持同名同年级的不同档案")
    if guardians(db, a.sid) != guardians(db, b.sid) or b.identity.user_id:
        raise HTTPException(409, "监护人不一致或被合并档案已开通登录，请先核对")
    old = b.sid
    b.identity.merged_into = a.sid
    db.query(Enrollment).filter_by(sid=old).update({"sid": a.sid})
    db.add(Event(actor=user.id, kind="merge", data=dict(old=old, sid=a.sid)))
    db.commit()
    return {"sid": a.sid}


@router.get("/family/shares")
def shares(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Share).filter(Share.source_id.in_(family_ids(db, user))).all()


@router.put("/family/shares/{source}/{target}/{subject}")
def share(
    source: int,
    target: int,
    subject: SubjectType,
    enabled: bool,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a, b = (db.get(Enrollment, i) for i in (source, target))
    if not a or not b or a.sid != b.sid or a.identity.primary_guardian != user.id or source == target:
        raise HTTPException(403, "仅主监护人可授权同一 SID 的其他教学空间")
    key = dict(source_id=source, target_id=target, subject=subject)
    db.query(Share).filter_by(**key).delete()
    if enabled:
        db.add(Share(**key))
    db.commit()
    return enabled


@router.get("/submissions/{sub_id}/pages/{index}")
def page(
    sub_id: int,
    index: int,
    question: int | None = None,
    clean: bool = False,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    sub = db.get(ExamSubmission, sub_id)
    if not sub:
        raise HTTPException(404, "原卷不存在")
    readable_submission(db, user, sub, tid)
    box = None
    if question is not None:
        q = next((q for q in sub.questions if q.id == question), None)
        if not q or not q.evidence or not q.evidence.box:
            raise HTTPException(404, "无定位信息")
        box = q.evidence.box
        index = q.evidence.page - 1
    if not 0 <= index < len(sub.raw_images):
        raise HTTPException(404, "原卷不存在")
    root = get_settings().upload_path.resolve()
    path = (root / sub.raw_images[index].removeprefix("/uploads/")).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "原卷不存在")
    if clean:
        from app.services.image_tools import erase_handwriting_file

        clean_path = path.with_name(path.stem + "_clean.jpg")
        if not clean_path.is_file():
            erase_handwriting_file(path, clean_path)
        path = clean_path
    if box:
        with Image.open(path) as img:
            coords = [int(n * img.size[i % 2] / 1000) for i, n in enumerate(box)]
            if coords[0] >= coords[2] or coords[1] >= coords[3]:
                raise HTTPException(404, "题目图片尺寸无效")
            buf = io.BytesIO()
            img.crop(coords).save(buf, format="JPEG", quality=95)
            return Response(
                buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
            )
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


def own_question(db, user, qid):
    q = db.get(QuestionRecord, qid)
    if not q:
        raise HTTPException(404, "题目不存在")
    _, role = assert_student_access(db, user, q.submission.student_id, subject=q.submission.exam.subject)
    if role != "student" or q.submission.status == "withdrawn":
        raise HTTPException(403, "仅限本人可见的答卷")
    return q


@router.post("/questions/{qid}/appeal")
def appeal(qid: int, payload: Reason, user=Depends(get_current_user), db: Session = Depends(get_db)):
    q = own_question(db, user, qid)
    if any(not a.resolved for a in q.appeals):
        raise HTTPException(409, "已提交复核")
    lock_submission(db, q.submission)
    db.add(Appeal(actor=user.id, question_id=qid, reason=payload.reason))
    q.teacher_verified = False
    q.submission.status = "review_needed"
    db.flush()
    recompute_student_mastery(db, q.submission.student, q.submission.exam.subject)
    return {"ok": True}


@router.get("/students/{st_id}/mistakes")
def mistakes(
    st_id: int,
    subject: SubjectType,
    offset: int = Query(0, ge=0),
    limit: int | None = Query(None, ge=1, le=500),
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    _, role = assert_student_access(db, user, st_id, tid, subject)
    items = []
    auto_papers = {
        p.submission_id: p
        for p in db.query(Paper).filter(Paper.student_id == st_id, Paper.submission_id.is_not(None))
    }
    from app.services.grading_evidence import collect_question_evidence_bundle
    from app.services.paper_scoring import find_corrupt_auto_item_reason

    fail_counts = dict(
        db.query(RetryLog.question_id, func.count(RetryLog.id))
        .join(QuestionRecord)
        .join(ExamSubmission)
        .filter(ExamSubmission.student_id == st_id, RetryLog.correct.is_(False))
        .group_by(RetryLog.question_id)
        .all()
    )
    reviews = {row.question_id: row for row in (
        db.query(Review).join(QuestionRecord).join(ExamSubmission).join(Exam)
        .filter(ExamSubmission.student_id == st_id, Exam.subject == subject)
    )}
    subs = [
        sub
        for sub in (
            db.query(ExamSubmission)
            .join(Exam)
            .filter(ExamSubmission.student_id == st_id, Exam.subject == subject)
            .options(
                joinedload(ExamSubmission.exam),
                selectinload(ExamSubmission.questions)
                .selectinload(QuestionRecord.knowledge_links)
                .joinedload(QuestionKnowledgeLink.knowledge_node),
                selectinload(ExamSubmission.questions).selectinload(QuestionRecord.appeals),
                selectinload(ExamSubmission.questions).joinedload(QuestionRecord.evidence),
            )
            .order_by(Exam.exam_date.desc())
        )
        if _is_countable_submission(sub)
    ]
    excluded_qids, meta_by_qid, item_by_qid = collect_question_evidence_bundle(
        db, subs, papers_by_sub_id=auto_papers
    )
    for sub in subs:
        diff_by_qid = {
            rq.id: max((lnk.knowledge_node.difficulty for lnk in rq.knowledge_links if lnk.knowledge_node), default=3)
            for rq in sub.questions
        }
        ser = _serialize_submission(
            sub, role=role, meta_by_qid=meta_by_qid, item_by_qid=item_by_qid
        )
        for q in ser.questions:
            is_excluded = q.id in excluded_qids
            q_meta = meta_by_qid.get(q.id) or {}
            is_suspect = q_meta.get("assessment") == "suspect"
            if is_excluded:
                if role != "teacher" or not is_suspect:
                    continue
                items.append(
                    dict(
                        **q.model_dump(),
                        exam=sub.exam.title,
                        submission=sub.id,
                        due=None,
                        ready=False,
                        retry=False,
                        step=0,
                        retrievability=None,
                        stability_days=None,
                        fsrs_difficulty=None,
                        forgetting_risk=None,
                        fsrs_next_days=None,
                        assessment="suspect",
                        reason_code=q_meta.get("reason_code"),
                        reason_detail=q_meta.get("reason_detail"),
                    )
                )
                continue
            if q.is_correct:
                continue
            record = reviews.get(q.id)
            due = record.due if record else sub.exam.exam_date + timedelta(days=1)
            step = record.step if record else 0
            fsrs = estimate_mistake_fsrs(
                step=step,
                exam_date=sub.exam.exam_date,
                due=due,
                node_difficulty=diff_by_qid.get(q.id, 3),
                retry_failures=fail_counts.get(q.id, 0),
                stored_stability=record.stability if record else None,
                stored_difficulty=record.difficulty if record else None,
                last_reviewed=record.last_reviewed if record else None,
                lapses=record.lapses if record else 0,
            )
            paper_row = auto_papers.get(sub.id)
            matched_item = item_by_qid.get(q.id)
            can_retry = False
            if (
                paper_row is not None
                and matched_item is not None
                and q.question_type in ("fill", "choice")
                and sub.status == "confirmed"
                and q.answer_state != "withheld"
                and find_corrupt_auto_item_reason(matched_item) is None
            ):
                can_retry = True
            items.append(
                dict(
                    **q.model_dump(),
                    exam=sub.exam.title,
                    submission=sub.id,
                    due=due,
                    ready=bool(due and due <= date.today()),
                    retry=can_retry,
                    step=step,
                    retrievability=fsrs.retrievability,
                    stability_days=fsrs.stability_days,
                    fsrs_difficulty=fsrs.difficulty,
                    forgetting_risk=fsrs.forgetting_risk,
                    fsrs_next_days=fsrs.next_interval_days,
                    assessment=q_meta.get("assessment", "normal"),
                    reason_code=q_meta.get("reason_code"),
                    reason_detail=q_meta.get("reason_detail"),
                )
            )
    items.sort(
        key=lambda i: (
            0 if i.get("assessment") == "suspect" else 1,
            i["due"] or date.max,
            i["retrievability"] if i["retrievability"] is not None else 101,
        )
    )
    return items[offset:offset + limit if limit is not None else None]


def schedule_question_review(db: Session, q: QuestionRecord, record: Review, rating: Rating) -> None:
    """Apply one review to the caller's transaction, whether graded or self-rated."""
    node_diff = max((lnk.knowledge_node.difficulty for lnk in q.knowledge_links if lnk.knowledge_node), default=3)
    fails = db.query(RetryLog).filter_by(question_id=q.id, correct=False).count()
    fsrs = estimate_mistake_fsrs(
        step=record.step,
        exam_date=q.submission.exam.exam_date,
        due=record.due,
        node_difficulty=node_diff,
        retry_failures=fails,
        stored_stability=record.stability,
        stored_difficulty=record.difficulty,
        last_reviewed=record.last_reviewed,
        lapses=record.lapses or 0,
    )
    upd = schedule_mistake_review(
        fsrs,
        rating=rating,
        step=record.step,
        lapses=record.lapses or 0,
    )
    record.step = upd.next_step
    record.stability = upd.stability_days
    record.difficulty = upd.difficulty
    record.lapses = upd.next_lapses
    record.last_reviewed = date.today()
    record.due = upd.next_due


class PracticeFeedback(BaseModel):
    rating: Rating = "good"


@router.post("/questions/{qid}/practice")
def reviewed(
    qid: int,
    payload: PracticeFeedback | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.grading_evidence import collect_question_assessments

    q = own_question(db, user, qid)
    sub = q.submission
    if not _is_countable_submission(sub):
        raise HTTPException(409, "答卷尚未确认，暂不调整复习计划")
    excluded_qids, _ = collect_question_assessments(db, [sub])
    if q.id in excluded_qids:
        raise HTTPException(409, "该题存在历史判分待核或未决申诉，暂不调整复习计划")
    record = db.get(Review, qid)
    if not record:
        record = Review(question_id=qid, step=0, due=sub.exam.exam_date + timedelta(days=1))
        db.add(record)
    if q.is_correct or not record.due or record.due > date.today():
        raise HTTPException(409, "该题今天无需复习")
    schedule_question_review(db, q, record, payload.rating if payload else "good")
    db.commit()
    return record.due


@router.get("/account/export")
def export(archive: bool = False, user=Depends(get_current_user), db: Session = Depends(get_db)):
    ids = family_ids(db, user)
    exp_role = "parent" if user.default_portal == "parent" else "student"
    result = dict(
        profile=_build_user_profile(db, user),
        students=[
            dict(name=s.name, sid=db.get(Enrollment, s.id).sid, student_no=s.student_no, grade=s.grade_label)
            for s in db.query(Student).filter(Student.id.in_(ids))
        ],
        submissions=[
            _serialize_submission(s, role=exp_role, db=db)
            for s in db.query(ExamSubmission).filter(ExamSubmission.student_id.in_(ids), ExamSubmission.status != "withdrawn")
        ],
        events=db.query(Event).filter_by(actor=user.id).all(),
        appeals=db.query(Appeal).filter_by(actor=user.id).all(),
        retries=db.query(RetryLog)
        .join(QuestionRecord)
        .join(ExamSubmission)
        .filter(ExamSubmission.student_id.in_(ids), ExamSubmission.status != "withdrawn")
        .all(),
        sharing=db.query(Share).filter(Share.source_id.in_(ids)).all(),
        review_queue=db.query(Review)
        .join(QuestionRecord)
        .join(ExamSubmission)
        .filter(ExamSubmission.student_id.in_(ids), ExamSubmission.status != "withdrawn")
        .all(),
    )
    if not archive:
        return result
    root = get_settings().upload_path.resolve()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("profile.json", json.dumps(jsonable_encoder(result), ensure_ascii=False, indent=2))
        for sub in result["submissions"]:
            for i, url in enumerate(sub.raw_images):
                path = (root / url.removeprefix("/uploads/")).resolve()
                if path.is_relative_to(root) and path.is_file():
                    z.write(path, f"submissions/{sub.id}/page-{i + 1}.jpg")
    return Response(
        buf.getvalue(), media_type="application/zip", headers={"Cache-Control": "private, no-store"}
    )


@router.get("/account/closure")
def closure_status(user=Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Closure, user.id)
    return row.due if row else None


@router.put("/account/closure")
def closure(cancel: bool, user=Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Closure, user.id)
    if cancel:
        if row:
            db.delete(row)
    elif not row:
        if db.query(TenantMembership).filter_by(user_id=user.id, role="owner").first():
            raise HTTPException(409, "请先完成教学空间交接")
        db.add(Closure(user_id=user.id, due=now() + timedelta(days=15)))
    db.commit()
    return closure_status(user, db)


def expire_accounts(db):
    for row in db.query(Closure).filter(Closure.due <= now(), Closure.closed.is_(False)):
        user = db.get(User, row.user_id)
        if db.query(TenantMembership).filter_by(user_id=user.id, role="owner").first():
            continue
        user.full_name, user.phone_or_email = "已注销", "closed-" + secrets.token_hex(20)
        user.hashed_password = hash_password(secrets.token_hex(32))
        db.query(StudentParentLink).filter_by(parent_user_id=user.id).delete()
        db.query(Assignment).filter_by(teacher_id=user.id).delete()
        db.query(TenantMembership).filter_by(user_id=user.id).delete()
        for identity in db.query(Identity).filter_by(primary_guardian=user.id):
            identity.primary_guardian = min(guardians(db, identity.sid), default=None)
        for identity in db.query(Identity).filter_by(user_id=user.id):
            identity.user_id = identity.pin_hash = None
        row.closed = True
    db.commit()


class Handoff(BaseModel):
    account: str
    password: str


@router.post("/account/handoff")
def handoff(
    payload: Handoff, ctx=Depends(owner), user=Depends(get_current_user), db: Session = Depends(get_db)
):
    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(403, "密码错误")
    successor = (
        db.query(TenantMembership)
        .join(User)
        .filter(
            TenantMembership.tenant_id == ctx[0].id,
            TenantMembership.role == "teacher",
            User.phone_or_email == payload.account.strip(),
        )
        .first()
    )
    if not successor or db.get(Closure, successor.user_id):
        raise HTTPException(409, "请指定本空间已获任课授权、未申请注销的老师")
    successor.role = "owner"
    ctx[1].role = "parent"
    db.query(Assignment).filter_by(tenant_id=ctx[0].id, teacher_id=user.id).delete()
    db.add(Event(actor=user.id, kind="handoff", data={"tenant": ctx[0].id, "next": successor.user_id}))
    db.commit()
    return {"ok": True}


class Correction(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    student_no: str = Field(min_length=1, max_length=40)


@router.post("/family/corrections/{st_id}")
def correct(st_id: int, payload: Correction, user=Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Enrollment, st_id)
    if not row or row.identity.primary_guardian != user.id:
        raise HTTPException(403, "仅主监护人可提交")
    db.add(
        Event(
            actor=user.id,
            kind="claim",
            data=dict(student=st_id, tenant=row.student.tenant_id, **payload.model_dump()),
        )
    )
    db.commit()
    return {"ok": True}


@router.get("/claims")
def claims(ctx=Depends(owner), db: Session = Depends(get_db)):
    return [
        dict(id=e.id, **e.data)
        for e in db.query(Event).filter_by(kind="claim")
        if e.data["tenant"] == ctx[0].id
    ]


@router.put("/claims/{claim_id}")
def resolve(claim_id: int, approve: bool, ctx=Depends(owner), db: Session = Depends(get_db)):
    event = db.get(Event, claim_id)
    if not event or event.kind != "claim" or event.data["tenant"] != ctx[0].id:
        raise HTTPException(404, "申请不存在")
    if approve:
        st = db.get(Student, event.data["student"])
        if (
            not st
            or st.tenant_id != ctx[0].id
            or db.get(Enrollment, st.id).identity.primary_guardian != event.actor
        ):
            raise HTTPException(409, "学生或监护关系已变更")
        no = event.data["student_no"].strip()
        if (
            not no
            or not event.data["name"].strip()
            or db.query(Student)
            .filter(Student.id != st.id, Student.tenant_id == ctx[0].id, Student.student_no == no)
            .first()
        ):
            raise HTTPException(409, "信息为空或学号重复")
        st.name, st.student_no = event.data["name"].strip(), no
    event.kind = "approved" if approve else "rejected"
    event.data = {**event.data, "reviewer": ctx[1].user_id}
    db.commit()
    return {"ok": True}
