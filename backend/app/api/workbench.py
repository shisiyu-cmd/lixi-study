"""Local exam master, distribution, paper entry and remediation endpoints."""

import io
import secrets
import shutil
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, Response
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.api.deps import check_subject, allowed, assert_student_access, get_current_user, get_active_teacher_tenant
from app.api.learning import tenant_header, own_question, schedule_question_review
from app.api.papers import access, grade, summary
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Exam, Student, KnowledgeNode, ExamSubmission
from app.api.paper_targets import recipients
from app.models.learning import ExamTemplate, Paper, Publication, Enrollment, RetryLog
from app.schemas.schemas import StageType, SubjectType
from app.services.grading import Item, evaluate_score, explanation
from app.services.variants import BANK, generate
from app.services.parser.vision_parser import preprocess_uploaded_files

router = APIRouter(prefix="/api/v1")


class Master(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=100)
    stage: StageType
    subject: SubjectType
    items: list[Item] = Field(min_length=1, max_length=20)
    version: int = Field(ge=0, default=0)


def owned(db, mem, pk):
    master = (
        db.query(ExamTemplate)
        .filter_by(id=pk, tenant_id=mem.tenant_id, teacher_id=mem.user_id, archived=False)
        .first()
    )
    if not master:
        raise HTTPException(404, "试卷模板不存在")
    check_subject(db, mem, master.subject)
    return master


def public_master(m):
    return dict(
        id=m.id,
        title=m.title,
        stage=m.stage,
        subject=m.subject,
        version=m.version,
        items=[{k: v for k, v in item.items() if k in Item.model_fields} for item in m.items],
    )


@router.get("/templates")
def templates(
    subject: SubjectType,
    stage: StageType,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    check_subject(db, mem, subject)
    rows = (
        db.query(ExamTemplate)
        .filter_by(tenant_id=tenant.id, teacher_id=mem.user_id, archived=False, stage=stage, subject=subject)
        .order_by(ExamTemplate.updated_at.desc())
    )
    return [public_master(m) for m in rows]


@router.get("/templates/sample")
def sample(
    node: int,
    kind: Literal["choice", "number"],
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    kp = db.get(KnowledgeNode, node)
    if not kp or kp.code not in BANK:
        raise HTTPException(422, "暂无该点变式，请手动录入")
    check_subject(db, ctx[1], kp.subject)
    it = generate([kp], 65, kind == "choice")[0]
    return Item(
        node=node,
        kind=kind,
        stem=it["stem"].split("（单位 ")[0] if kind == "number" else it["stem"],
        choices=it["choices"],
        key=it["key"],
        solution=it["solution"],
        unit=it["unit"] if kind == "number" else "",
        points=5,
    )


@router.post("/templates")
def save_template(
    body: Master,
    template_id: int | None = None,
    ctx=Depends(get_active_teacher_tenant),
    db: Session = Depends(get_db),
):
    tenant, mem = ctx
    check_subject(db, mem, body.subject)
    nodes = {n.id: n for n in db.query(KnowledgeNode).filter_by(stage=body.stage, subject=body.subject)}
    items = []
    for i, q in enumerate(body.items, 1):
        if q.node not in nodes:
            raise HTTPException(422, f"第 {i} 题知识点与学科或学段不符")
        if q.kind == "reaction" and body.subject != "chemistry":
            raise HTTPException(422, "化学方程式仅可用于化学")
        if any(
            ord(c) < 32 and c not in "\r\n\t"
            for text in [body.title, q.stem, q.key, q.solution, *q.choices, *[s.name for s in q.rubric]]
            for c in text
        ):
            raise HTTPException(422, "内容含无法打印的控制字符")
        n = nodes[q.node]
        items.append(dict(**q.model_dump(), code=n.code, name=n.name))
    from app.services.paper_scoring import validate_auto_item_keys

    validate_auto_item_keys(items, reject_legacy_defects=True)
    data = dict(title=body.title, stage=body.stage, subject=body.subject, items=items)
    if template_id is None:
        row = ExamTemplate(**data, tenant_id=tenant.id, teacher_id=mem.user_id)
        db.add(row)
    else:
        row = owned(db, mem, template_id)
        if row.stage != body.stage or row.subject != body.subject:
            raise HTTPException(422, "已保存模板不可改变学段或学科")
        if (
            not db.query(ExamTemplate)
            .filter_by(id=row.id, version=body.version, archived=False)
            .update(dict(**data, version=body.version + 1), synchronize_session=False)
        ):
            raise HTTPException(409, "该模板已有新版本，请重新打开或另存")
    db.commit()
    return public_master(row)


@router.post("/templates/{pk}/archive")
def archive(pk: int, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)):
    row = owned(db, ctx[1], pk)
    row.archived = True
    db.commit()
    return True


class Dispatch(BaseModel):
    version: int
    scope: Literal["classroom", "student"]
    target: int
    due: date | None = None
    request_key: UUID


@router.post("/templates/{pk}/dispatch")
def dispatch(pk: int, body: Dispatch, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)):
    tenant, mem = ctx
    master = owned(db, mem, pk)
    if body.version != master.version:
        raise HTTPException(409, "模板已更新，请加载最新版本")
    if body.due and body.due < date.today():
        raise HTTPException(422, "截止日不能早于今天")
    members = recipients(db, ctx, master, body)
    exam = Exam(
        tenant_id=tenant.id,
        stage=master.stage,
        subject=master.subject,
        classroom_id=members[0].classroom_id,
        title=master.title,
        source_mode="custom",
        total_score=sum(i["points"] for i in master.items),
        created_by=mem.user_id,
    )
    db.add(exam)
    db.flush()
    db.add(
        Publication(
            exam_id=exam.id,
            template_id=pk,
            version=master.version,
            request_key=str(body.request_key),
            due=body.due,
        )
    )
    from app.services.paper_snapshot import ensure_item_identities, stamp_paper_manifest

    from app.services.paper_scoring import align_scores, validate_auto_item_keys, verify_scores
    frozen_items = ensure_item_identities(align_scores(master.items or []))
    validate_auto_item_keys(frozen_items, reject_legacy_defects=True)
    verify_scores(frozen_items)
    for student in members:
        p = Paper(student_id=student.id, exam_id=exam.id, items=frozen_items, token=secrets.token_hex(12))
        p.exam = exam
        stamp_paper_manifest(p)
        db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "请勿重复派发，查看派发记录核实")
    return dict(id=exam.id, count=len(members))


@router.get("/assignments/progress")
def progress(subject: SubjectType, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)):
    tenant, mem = ctx
    check_subject(db, mem, subject)
    rows = (
        db.query(Paper, Student, Exam, Enrollment.sid, Publication.due, ExamSubmission)
        .join(Student, Student.id == Paper.student_id)
        .join(Exam, Exam.id == Paper.exam_id)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(Publication, Publication.exam_id == Paper.exam_id)
        .outerjoin(ExamSubmission, ExamSubmission.id == Paper.submission_id)
        .filter(Exam.tenant_id == tenant.id, Exam.subject == subject, allowed(db, mem, subject))
        .order_by(Exam.id.desc(), Student.id)
    )
    groups = {}
    for p, student, exam, sid, due, sub in rows:
        g = groups.setdefault(
            exam.id,
            dict(
                id=exam.id,
                title=exam.title,
                stage=exam.stage,
                mode=exam.source_mode,
                date=exam.exam_date,
                total=p.total_score,
                due=due,
                count=len(p.items),
                students=[],
            ),
        )
        g["students"].append(
            dict(
                id=p.id,
                total=p.total_score, count=len(p.items), revision=p.revision,
                name=student.name,
                sid=sid,
                status=sub.status if sub else "open",
                submission=p.submission_id,
                score=sub.total_obtained if sub and sub.status == "confirmed" else None,
            )
        )
    for group in groups.values():
        for field in ("count", "total"):
            values = [row[field] for row in group["students"]]
            group[field + "_min"], group[field] = min(values), max(values)
    return list(groups.values())


def targets(db, ctx, exam_id):
    tenant, mem = ctx
    exam = db.query(Exam).filter_by(id=exam_id, tenant_id=tenant.id).first()
    if not exam or exam.source_mode not in ("class", "custom", "single"):
        raise HTTPException(404, "仅同卷支持统一录入")
    q = (
        db.query(Paper, Enrollment.sid)
        .join(Enrollment, Enrollment.student_id == Paper.student_id)
        .filter(
            Paper.exam_id == exam_id,
            Paper.student_id.in_(select(Student.id).where(allowed(db, mem, exam.subject))),
        )
    )
    rows = q.all()
    if not rows:
        raise HTTPException(403, "没有任教权限")
    return {p.id: (p, sid) for p, sid in rows}


def _legacy_header(p):
    return ["卷号", "SID", "姓名"] + [f"第{i}题" for i in range(1, len(p.items) + 1)]


def header(p):
    """Per-row version-bound sheet header (keeps D2=第1题 for teacher ergonomics, appends 版本 & 试卷指纹)."""
    return _legacy_header(p) + ["版本", "试卷指纹"]


def _paper_version_stamp(p: Paper) -> tuple[int, str]:
    from app.services.paper_snapshot import compute_manifest_version, ensure_item_identities

    rev = int(getattr(p, "revision", 1) or 1)
    mv = getattr(p, "manifest_version", None) or compute_manifest_version(
        ensure_item_identities(list(p.items or [])),
        title=p.exam.title,
        stage=p.exam.stage,
        subject=p.exam.subject,
    )
    return rev, mv


@router.get("/assignments/{exam_id}/sheet")
def sheet(exam_id: int, ctx=Depends(get_active_teacher_tenant), db: Session = Depends(get_db)):
    roster = targets(db, ctx, exam_id)
    sample_p = max((pair[0] for pair in roster.values()), key=lambda paper: len(paper.items))
    book = Workbook()
    ws = book.active
    ws.title = "答卷录入"
    ws.append(header(sample_p))
    ws.freeze_panes = "D2"
    n_items = len(sample_p.items)
    for p, sid in roster.values():
        if p.submission_id:
            continue
        cur_rev, cur_mv = _paper_version_stamp(p)
        ws.append([p.id, sid, p.student.name] + [""] * n_items + [cur_rev, cur_mv])
        ws.cell(ws.max_row, 3).data_type = "s"
        for cell in ws[ws.max_row][3 : 3 + n_items]:
            cell.number_format = "@"
        if len(p.items) < n_items:
            from openpyxl.styles import PatternFill
            from openpyxl.comments import Comment
            for cell in ws[ws.max_row][3 + len(p.items):3 + n_items]:
                cell.fill = PatternFill("solid", fgColor="CBD5E1")
                cell.comment = Comment(f"此卷共 {len(p.items)} 题，本格请留空", "理析学情")
        ws.cell(ws.max_row, 3 + n_items + 2).number_format = "@"
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 18
    buf = io.BytesIO()
    book.save(buf)
    return Response(
        buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@router.post("/assignments/{exam_id}/sheet")
def import_sheet(
    exam_id: int,
    file: UploadFile = File(...),
    ctx=Depends(get_active_teacher_tenant),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roster = targets(db, ctx, exam_id)
    sample_p = max((pair[0] for pair in roster.values()), key=lambda paper: len(paper.items))
    n_items = len(sample_p.items)
    expected = header(sample_p)
    legacy_expected = _legacy_header(sample_p)
    if (file.size or 0) > 5_000_000:
        raise HTTPException(413, "文件超过 5 MB")
    try:
        from zipfile import ZipFile

        with ZipFile(file.file) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 30_000_000:
                raise ValueError
        file.file.seek(0)
        book = load_workbook(file.file, read_only=True, data_only=False)
        ws = book.active
        if (ws.max_row or 0) > 1001 or (ws.max_column or 0) > len(expected):
            raise ValueError
        rows = list(
            ws.iter_rows(values_only=True, max_col=len(expected), max_row=min(ws.max_row or 1002, 1002))
        )
        book.close()
    except Exception:
        raise HTTPException(422, "请使用下载的 xlsx 模板，最多 1000 行")
    if len(rows) > 1001 or not rows:
        raise HTTPException(422, "表头不匹配，请重新下载")
    head_row = [c for c in rows[0] if c is not None]
    if head_row == expected:
        has_version_cols = True
    elif head_row == legacy_expected and all(len(pair[0].items) == n_items for pair in roster.values()):
        has_version_cols = False
    else:
        raise HTTPException(422, "表头不匹配，请重新下载")
    pending = {}
    for i, row in enumerate(rows[1:], 2):
        ans_slice = row[3 : 3 + n_items]
        if not any(x is not None and str(x).strip() != "" for x in ans_slice):
            continue
        pair = roster.get(row[0])
        if not pair or pair[1] != row[1] or pair[0].student.name != row[2]:
            raise HTTPException(422, f"第 {i} 行卷号、SID 或姓名不匹配")
        p = pair[0]
        if p.submission_id or p.id in pending:
            raise HTTPException(409, f"第 {i} 行试卷已提交或重复")
        cur_rev, cur_mv = _paper_version_stamp(p)
        if has_version_cols:
            raw_rev = row[3 + n_items] if len(row) > 3 + n_items else None
            raw_mv = row[3 + n_items + 1] if len(row) > 3 + n_items + 1 else None
            try:
                sheet_rev = int(str(raw_rev).strip()) if raw_rev is not None and str(raw_rev).strip() != "" else None
            except (TypeError, ValueError):
                sheet_rev = -1
            sheet_mv = str(raw_mv).strip() if raw_mv is not None else ""
            if sheet_rev != cur_rev or not sheet_mv or sheet_mv != cur_mv:
                raise HTTPException(
                    409,
                    f"第 {i} 行试卷已修订（当前第 {cur_rev} 版），Excel 模板版本已过期，请重新下载最新答案表核对题序后再导入",
                )
        elif cur_rev > 1:
            raise HTTPException(
                409,
                f"第 {i} 行使用不含版本号的旧版 Excel 模板，且该试卷已修订至第 {cur_rev} 版，请重新下载最新答案表核对题序后再导入",
            )
        if any(x is not None and str(x).strip() for x in ans_slice[len(p.items):]):
            raise HTTPException(422, f"第 {i} 行只有 {len(p.items)} 题，请清空灰色单元格")
        answers = [str(x).strip() if x is not None else "" for x in ans_slice[:len(p.items)]]
        if any(a.startswith("=") for a in answers):
            raise HTTPException(422, f"第 {i} 行不支持 Excel 公式，请填写答案文本")
        pending[p.id] = (p, answers, cur_rev, cur_mv)
    if not pending:
        raise HTTPException(422, "表格中没有可录入的答案")
    reviews = 0
    for p, answers, lock_rev, lock_mv in pending.values():
        sub = grade(
            db,
            p,
            user,
            answers,
            role="teacher",
            commit=False,
            expected_revision=lock_rev,
            expected_manifest_version=lock_mv,
        )
        reviews += int(sub.status == "review_needed")
    db.commit()
    return dict(count=len(pending), reviews=reviews)


@router.post("/papers/{pid}/entry")
def entry(
    pid: int,
    answers: str = Form(...),
    files: list[UploadFile] = File(default=[]),
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    from app.api.papers import Answers, validate_submission_version
    from pydantic import ValidationError

    p, role = access(db, user, tid, pid, True)
    if role not in ("teacher", "student"):
        raise HTTPException(403, "仅任课老师可代录，学生可本人作答")
    if p.submission_id:
        raise HTTPException(409, "此卷已交")
    try:
        parsed_body = Answers.model_validate_json(answers)
        parsed = parsed_body.answers
    except ValidationError:
        raise HTTPException(422, "答案列表格式无效")
    if len(parsed) != len(p.items):
        raise HTTPException(422, "题数与试卷不符")
    force_review = validate_submission_version(p, parsed_body)
    if role == "student" and any(
        not a.strip() and not (q.get("kind") == "manual" and files) for q, a in zip(p.items, parsed)
    ):
        raise HTTPException(422, "请完成所有题目后再提交")
    if len(files) > 6 or sum(f.size or 0 for f in files) > 30_000_000:
        raise HTTPException(413, "最多 6 个文件，合计 30 MB")
    root = get_settings().upload_path
    folder = root / f"tenant_{p.exam.tenant_id}" / "entries" / secrets.token_hex(12)
    pages = []
    try:
        if files:
            folder.mkdir(parents=True)
            for i, f in enumerate(files):
                ext = Path(f.filename or "").suffix.lower()
                if ext not in (".jpg", ".jpeg", ".png", ".webp", ".pdf"):
                    raise HTTPException(422, "仅支持 JPEG、PNG、WebP 或 PDF")
                path = folder / f"raw{i}{ext}"
                with path.open("wb") as dest:
                    shutil.copyfileobj(f.file, dest)
                try:
                    if ext == ".pdf":
                        import pypdfium2 as pdfium

                        pdf = pdfium.PdfDocument(str(path))
                        size = len(pdf)
                        pdf.close()
                        if size > 6:
                            raise ValueError
                    images = preprocess_uploaded_files([path], folder / str(i))
                    if not images or len(images) + len(pages) > 6:
                        raise ValueError
                except Exception:
                    raise HTTPException(422, "无法读取原卷，请检查文件，总页数不超过 6 页")
                pages.extend(["/uploads/" + a.relative_to(root).as_posix() for a in images])
                path.unlink()
        result = grade(
            db,
            p,
            user,
            parsed,
            role=role,
            pages=pages,
            commit=False,
            hints_used=parsed_body.hints_used,
            force_review_reason=force_review,
            expected_revision=parsed_body.expected_revision if parsed_body.expected_revision is not None else int(getattr(p, "revision", 1) or 1),
            expected_manifest_version=parsed_body.manifest_version or getattr(p, "manifest_version", None),
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        if folder.exists() and folder.resolve().is_relative_to(root.resolve()):
            shutil.rmtree(folder)
        raise


@router.get("/students/{sid}/plan")
def plan(
    sid: int,
    subject: SubjectType,
    tid: int | None = tenant_header,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.study import daily

    st, _ = assert_student_access(db, user, sid, tid, subject)
    return daily(db, st, subject)


class Remedy(BaseModel):
    subject: SubjectType
    target: int


@router.post("/students/{sid}/remedy")
def remedy(
    sid: int,
    payload: Remedy,
    user=Depends(get_current_user),
    tid: int | None = tenant_header,
    db: Session = Depends(get_db),
):
    from app.services.study import daily

    st, role = assert_student_access(db, user, sid, tid, payload.subject, write=True)
    report = daily(db, st, payload.subject)
    route = report["route"]
    if not route or route[-1]["id"] != payload.target:
        raise HTTPException(409, "薄弱点已更新，请刷新复习计划")
    if not route[-1]["rule"]:
        raise HTTPException(422, "该知识点尚无数值变式")
    count = 3 if role == "student" else 5
    selections = []
    if len(route) > 1 and route[0]["rule"]:
        selections.extend([(db.get(KnowledgeNode, route[0]["id"]), 80)] * (1 if count == 3 else 2))
    selections.extend([(db.get(KnowledgeNode, payload.target), 65)] * (count - len(selections)))
    title = "今日巩固 · " + route[-1]["chapter"]
    prev = (
        db.query(Paper)
        .join(Exam)
        .filter(
            Paper.student_id == sid,
            Exam.subject == payload.subject,
            Exam.title == title,
            Exam.stage == st.stage,
            Paper.submission_id.is_(None),
        )
        .first()
    )
    if prev and prev.items[-1]["node"] == payload.target:
        return summary(prev, role)
    from app.services.paper_scoring import align_scores
    raw_items = generate(selections, 65, False)
    for it in raw_items:
        it.setdefault("points", 5)
    items = align_scores(raw_items)
    exam = Exam(
        tenant_id=st.tenant_id,
        classroom_id=st.classroom_id,
        stage=st.stage,
        subject=payload.subject,
        source_mode="single",
        created_by=user.id,
        title=title,
        total_score=count * 5,
    )
    paper = Paper(student_id=sid, exam=exam, items=items, token=secrets.token_hex(12))
    db.add(paper)
    db.commit()
    return summary(paper, role)


class Retry(BaseModel):
    answer: str = Field(min_length=1, max_length=240)


@router.post("/questions/{qid}/retry")
def retry(qid: int, body: Retry, user=Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.learning import Review
    from app.services.grading_evidence import collect_question_evidence_bundle
    from app.services.paper_scoring import find_corrupt_auto_item_reason
    from datetime import timedelta

    q = own_question(db, user, qid)
    sub = q.submission
    paper = db.query(Paper).filter_by(submission_id=sub.id).first()
    if sub.status != "confirmed" or not paper or q.is_correct:
        raise HTTPException(422, "仅已确认的在线错题支持自动重做")
    excluded_qids, meta_by_qid, item_by_qid = collect_question_evidence_bundle(
        db, [sub], papers_by_sub_id={sub.id: paper}
    )
    q_meta = meta_by_qid.get(q.id) or {}
    item = item_by_qid.get(q.id)
    if q.id in excluded_qids or q_meta.get("answer_state") == "withheld":
        raise HTTPException(422, "该题存在历史判分待核或参考答案受限，暂不支持自动重做。本次不调整复习计划。")
    if item is None:
        raise HTTPException(422, "未可靠匹配到原派发试题，暂不支持自动重做。本次不调整复习计划。")
    if item.get("kind") == "manual":
        raise HTTPException(422, "解答题请对照采分点复习")
    corrupt_reason = find_corrupt_auto_item_reason(item)
    if corrupt_reason:
        raise HTTPException(422, f"{corrupt_reason}。本次不调整复习计划。")
    result = evaluate_score(item, body.answer, subject=sub.exam.subject)
    if result.get("needs_review"):
        raise HTTPException(422, "答案暂时无法自动核对，请与老师确认。本次不调整复习计划。")
    ok, error = result["correct"], result.get("error")
    db.add(RetryLog(question_id=q.id, correct=ok))
    record = db.get(Review, q.id)
    if not record:
        record = Review(question_id=q.id, due=sub.exam.exam_date + timedelta(days=1), step=0)
        db.add(record)
    # Early correct answers are practice only. A lapse always needs follow-up.
    if not ok or (record.due and record.due <= date.today()):
        db.flush()
        schedule_question_review(db, q, record, "good" if ok else "again")
    db.commit()
    return dict(correct=ok, error=error, solution=explanation(item), next=record.due)
