from io import BytesIO
from zipfile import ZipFile

from app.core.database import get_db
from app.main import app
from app.models.entities import TenantMembership
from app.models.learning import Assignment

API = "/api/v1"
DRAFTS = API + "/paper-drafts"
SCOPE = {"subject": "physics", "stage": "senior"}
PAYLOAD = dict(**SCOPE, paper_format="all_choice", count=4, total=20)


def register(client, tag):
    res = client.post(
        API + "/auth/register",
        json={
            "phone_or_email": f"{tag}@draft.test",
            "full_name": "测试老师",
            "password": "sample-password",
            "portal": "teacher",
            "tenant_type": "tutor",
        },
    ).json()
    return {
        "Authorization": "Bearer " + res["access_token"],
        "X-Portal": "teacher",
        "X-Tenant-Id": str(res["user"]["tenants"][0]["id"]),
    }, res["user"]["id"]


def test_zero_roster_generate_edit_print_without_dispatch(client):
    h, _ = register(client, "start")
    res = client.post(DRAFTS, headers=h, json=PAYLOAD)
    assert res.status_code == 200, res.text
    paper = res.json()
    assert paper["mode"] == "draft" and paper["student_id"] is None
    assert len(paper["items"]) == 4 and paper["total"] == 20
    path = DRAFTS + "/" + str(paper["id"])
    updated = client.put(path + "/items", headers=h, json={"points": {"0": 7}})
    assert updated.json()["total"] == 22
    assert client.get(DRAFTS, params=SCOPE, headers=h).json()[0]["total"] == 22
    for kind in ["student", "key", "sheet"]:
        assert client.get(path + "/pdf/" + kind, headers=h).content.startswith(b"%PDF")
    for kind in ["word", "answers"]:
        with ZipFile(
            BytesIO(client.get(path + "/pdf/" + kind, headers=h).content)
        ) as doc:
            assert b"________" in doc.read("word/document.xml")
    assert client.get(path + "/spec.xlsx", headers=h).content.startswith(b"PK")
    with ZipFile(BytesIO(client.get(path + "/pdf/zip", headers=h).content)) as z:
        assert len(z.namelist()) == 2
    for url in [
        "/students",
        "/papers?subject=physics",
        "/assignments/progress?subject=physics",
    ]:
        assert client.get(API + url, headers=h).json() == []
    assert (
        client.post(DRAFTS, headers=h, json=dict(PAYLOAD, student_id=1)).status_code
        == 422
    )
    assert client.post(API + "/papers", headers=h, json=PAYLOAD).status_code == 422


def test_drafts_recheck_teacher_owner_space_and_subject(client):
    h, _ = register(client, "private")
    other, uid = register(client, "other")
    pid = client.post(DRAFTS, headers=h, json=PAYLOAD).json()["id"]
    path = DRAFTS + "/" + str(pid)
    for headers, status in [
        (other, 404),
        ({**h, "X-Portal": "parent"}, 403),
        ({**h, "X-Portal": "student"}, 403),
        ({**other, "X-Tenant-Id": h["X-Tenant-Id"]}, 403),
    ]:
        assert client.get(path + "/pdf/key", headers=headers).status_code == status
        assert (
            client.put(
                path + "/items", headers=headers, json={"remove": [0]}
            ).status_code
            == status
        )
    db = next(app.dependency_overrides[get_db]())
    tid = int(h["X-Tenant-Id"])
    db.add(TenantMembership(tenant_id=tid, user_id=uid, role="teacher"))
    assignment = Assignment(
        tenant_id=tid, teacher_id=uid, scope="classroom", target_id=1, subject="physics"
    )
    db.add(assignment)
    db.commit()
    colleague = {**other, "X-Tenant-Id": str(tid)}
    assert client.get(path + "/spec.xlsx", headers=colleague).status_code == 404
    assert (
        client.post(
            DRAFTS, headers=colleague, json=dict(PAYLOAD, subject="math")
        ).status_code
        == 403
    )
    own_id = client.post(DRAFTS, headers=colleague, json=PAYLOAD).json()["id"]
    db.delete(assignment)
    db.commit()
    db.close()
    assert client.get(DRAFTS, params=SCOPE, headers=colleague).status_code == 403
    assert (
        client.get(f"{DRAFTS}/{own_id}/pdf/key", headers=colleague).status_code == 403
    )
