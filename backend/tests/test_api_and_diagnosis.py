from fastapi.testclient import TestClient

def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_knowledge_graph_all_eight_tracks(client: TestClient):
    for stage in ("junior", "senior"):
        for subject in ("math", "physics", "chemistry", "biology"):
            res = client.get(f"/api/v1/knowledge-graph?stage={stage}&subject={subject}")
            assert res.status_code == 200
            data = res.json()
            assert len(data["nodes"]) >= 8
            assert len(data["edges"]) >= 4
            assert len(data["error_types"]) >= 5


def test_multi_tenant_isolation_and_parent_sync_flow(client: TestClient):
    # 1. Register Teacher A (tutor workspace) and Teacher B (school workspace)
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "phone_or_email": "teacher_a@test.com",
            "full_name": "李老师",
            "password": "password123",
            "portal": "teacher",
            "tenant_name": "李老师物理家教工作室",
            "tenant_type": "tutor",
        },
    )
    assert reg_a.status_code == 200
    token_a = reg_a.json()["access_token"]

    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "phone_or_email": "teacher_b@test.com",
            "full_name": "王老师",
            "password": "password123",
            "portal": "teacher",
            "tenant_name": "实验中学高二年级组",
            "tenant_type": "school",
        },
    )
    assert reg_b.status_code == 200
    token_b = reg_b.json()["access_token"]

    # 2. Teacher A creates a senior student
    cls_res = client.get("/api/v1/classrooms", headers=_auth_header(token_a))
    assert cls_res.status_code == 200
    cls_id = cls_res.json()[0]["id"]

    stu_res = client.post(
        "/api/v1/students",
        headers=_auth_header(token_a),
        json={
            "name": "小明",
            "classroom_id": cls_id,
            "stage": "senior",
            "grade_label": "高二",
        },
    )
    assert stu_res.status_code == 200
    student = stu_res.json()
    student_id = student["id"]
    bind_code = student["bind_code"]

    # 3. Verify Teacher B is blocked from accessing Teacher A's student
    forbidden = client.get(
        f"/api/v1/analytics/students/{student_id}?subject=physics",
        headers=_auth_header(token_b),
    )
    assert forbidden.status_code == 403

    # 4. Register Parent and bind to student using bind_code
    reg_p = client.post(
        "/api/v1/auth/register",
        json={
            "phone_or_email": "parent_xm@test.com",
            "full_name": "小明家长",
            "password": "password123",
            "portal": "parent",
        },
    )
    assert reg_p.status_code == 200
    token_p = reg_p.json()["access_token"]

    bind_res = client.post(
        "/api/v1/parent/bind",
        headers=_auth_header(token_p),
        json={"bind_code": bind_code, "relation_label": "爸爸"},
    )
    assert bind_res.status_code == 200
    assert bind_res.json()["id"] == student_id

    # 5. Parent uploads a physics exam (demo_mode=true for deterministic test)
    up_res = client.post(
        "/api/v1/submissions/upload",
        headers=_auth_header(token_p),
        data={
            "student_id": str(student_id),
            "subject": "physics",
            "title": "高二物理期中卷",
            "total_score": "100",
            "demo_mode": "true",
        },
    )
    assert up_res.status_code == 200
    submission = up_res.json()
    assert submission["uploader_role"] == "parent"
    assert len(submission["questions"]) >= 3

    # 6. Teacher A immediately sees the parent-uploaded exam on Teacher Dashboard
    dash_res = client.get(
        "/api/v1/analytics/dashboard?subject=physics",
        headers=_auth_header(token_a),
    )
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["total_students"] == 1
    assert dash["total_submissions"] == 1
    assert len(dash["class_weak_points"]) >= 1

    # 7. Teacher A reviews & confirms the submission
    review_questions = [
        {
            "id": q["id"],
            "obtained_score": q["obtained_score"],
            "max_score": q["max_score"],
            "is_correct": q["is_correct"],
            "error_type": q["error_type"],
            "ai_analysis": q["ai_analysis"],
            "knowledge_node_ids": q["knowledge_node_ids"],
            "teacher_verified": True,
        }
        for q in submission["questions"]
    ]
    rev_res = client.put(
        f"/api/v1/submissions/{submission['id']}/review",
        headers=_auth_header(token_a),
        json={"questions": review_questions, "confirm": True},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "confirmed"

    # 8. Both Teacher A and Parent get rich diagnosis report with prerequisite root causes
    diag_res = client.get(
        f"/api/v1/analytics/students/{student_id}?subject=physics",
        headers=_auth_header(token_p),
    )
    assert diag_res.status_code == 200
    report = diag_res.json()
    assert report["submission_count"] == 1
    assert len(report["weak_points"]) >= 1
    assert len(report["root_causes"]) >= 1
    assert len(report["actionable_advice"]) >= 1
