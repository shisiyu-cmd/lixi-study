"""理析学情判分修复验收。只调用本地纯函数，不启动服务，不读写业务库。"""

import argparse
from collections import Counter
from copy import deepcopy
import json
from math import isclose, isfinite
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True


def dispatch_check(case, validate, corrupt_reason, http_error):
    """一条派发校验同时检查历史卷保护，防止只改保存或派发的一侧。"""
    item = deepcopy(case["item"])
    expected = {"invalid": 422, "valid": 200, "legacy": 409}[case["validity"]]
    try:
        validate([item], reject_legacy_defects=True)
        status = 200
    except http_error as exc:
        status = exc.status_code
    reason = corrupt_reason(deepcopy(case["item"]))
    actual = {"http": status, "unsafe": bool(reason)}
    wanted = {"http": expected, "unsafe": expected != 200}
    if actual != wanted:
        return {"expected": wanted, "actual": actual}


def grade_check(case, check, evaluate):
    item = deepcopy(case["item"])
    result = evaluate(item, check["answer"], max_points=item["points"], subject=case["subject"])
    expected = {
        "correct": check["score"] == item["points"] and not check["needs_review"],
        "needs_review": check["needs_review"],
        "score": check["score"],
    }
    actual = {
        "correct": result.get("correct"),
        "needs_review": bool(result.get("needs_review")),
        "score": result.get("score"),
    }
    if "marks" in check:
        expected["marks"] = check["marks"]
        details = result.get("details") or []
        actual["marks"] = [v.get("status") for v in details]
        expected["sum"] = check["score"]
        actual["sum"] = sum(v["score"] for v in details)
    def matches(k):
        if k in {"sum", "score"}:
            v = actual[k]
            return type(v) in (float, int) and isfinite(v) and isclose(v, expected[k], rel_tol=0, abs_tol=1e-6)
        if isinstance(expected[k], bool):
            return expected[k] is actual[k]
        return expected[k] == actual[k]
    if not all(matches(k) for k in expected):
        return {"answer": check["answer"], "expected": expected, "actual": actual}


def run(cases, folder):
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.update(
        APP_ENV="development",
        DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
        UPLOAD_DIR=str(folder / "uploads"),
        SECRET_KEY=secrets.token_urlsafe(48),
        VISION_API_KEY="", VISION_BASE_URL="http://127.0.0.1:1",
        REDIS_URL="", LOCAL_OCR_URL="", LOCAL_OCR_TOKEN="", EMBEDDING_MODEL="",
    )
    from app.core.config import Settings
    Settings.model_config["env_file"] = None
    from fastapi import HTTPException
    from app.services.grading import evaluate_score
    from app.services.paper_scoring import find_corrupt_auto_item_reason, validate_auto_item_keys

    total = Counter()
    failures = []
    for case in cases:
        for n, check in enumerate([None, *case["checks"]]):
            phase = "dispatch" if n == 0 else f"grade-{n}"
            total[case["group"]] += 1
            try:
                if n == 0:
                    issue = dispatch_check(case, validate_auto_item_keys, find_corrupt_auto_item_reason, HTTPException)
                else:
                    issue = grade_check(case, check, evaluate_score)
            except Exception as exc:
                issue = {"exception": type(exc).__name__}
            if issue:
                failures.append({"case": case["id"], "phase": phase, "group": case["group"], **issue})
    failed = Counter(f["group"] for f in failures)
    return {
        "cases": len(cases),
        "checks": sum(total.values()),
        "passed": sum(total.values()) - len(failures),
        "failed": len(failures),
        "groups": {key: {"checks": value, "failed": failed[key]} for key, value in total.items()},
        "failures": failures,
    }


def main():
    suite = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    cases = suite["cases"]
    if suite["format"] != 1 or not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("验收用例版本或编号异常")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=sorted({c["group"] for c in cases}))
    parser.add_argument("--json", action="store_true", help="在标准输出打印完整 JSON 结果")
    args = parser.parse_args()
    if args.group:
        cases = [c for c in cases if c["group"] == args.group]
    with TemporaryDirectory(prefix="lixi-grading-check-") as temp:
        report = run(cases, Path(temp))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['cases']} 组输入，{report['checks']} 项断言，{report['passed']} 项通过，{report['failed']} 项失败")
        for group, data in report["groups"].items():
            print(f"  {group:<12} {data['failed']:>3} / {data['checks']:>3} 未通过")
        for issue in report["failures"][:6]:
            print(json.dumps(issue, ensure_ascii=False))
        if len(report["failures"]) > 6:
            print("加 --json 查看完整差异。")
    return int(bool(report["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
