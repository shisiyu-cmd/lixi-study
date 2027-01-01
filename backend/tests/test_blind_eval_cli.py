"""Comprehensive CLI & unit regression tests for T01 blind evaluation gate.

Locks:
1. Full backward compatibility for legacy ``blind_eval_harness.py`` (no-arg builtin benchmark
   + 9 legacy ``--dataset-dir`` report-only cases).
2. Strict ``--gate --profile fixture`` behavior on all 9 oracle cases from the 2.0 Masterplan
   (exit codes, primary reason codes, independent spatial alignment 0/2 on swapped crops,
   ``committed_auto_errors is None`` when decision events are absent).
3. Extended v2 contract & edge cases: shuffled predictions pass, empty predictions list exits 1,
   decision events separate ``committed_auto_errors`` from ``high_confidence_score_errors``,
   cross-page incomplete fragments fail, ambiguous bboxes fail, unverifiable alignment (no bbox)
   exits 2, release profile refuses synthetic datasets & missing decisions, CLI parse errors,
   and atomic JSON report writing.
"""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "backend" / "scripts" / "blind_eval_harness.py"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _isolated_env(tmp: Path) -> dict[str, str]:
    keep = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in (
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "PATHEXT",
            "OS",
            "COMSPEC",
            "LANG",
            "SYSTEMDRIVE",
            "HOME",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "LD_LIBRARY_PATH",
        )
    }
    keep.update(
        TEMP=str(tmp),
        TMP=str(tmp),
        TMPDIR=str(tmp),
        APP_ENV="development",
        DATABASE_URL="sqlite:///" + (tmp / "offline.db").as_posix(),
        UPLOAD_DIR=str(tmp / "uploads"),
        SECRET_KEY=secrets.token_urlsafe(32),
        VISION_API_KEY="",
        VISION_BASE_URL="http://127.0.0.1:1",
        REDIS_URL="",
        LOCAL_OCR_URL="",
        EMBEDDING_MODEL="",
        OPENBLAS_NUM_THREADS="1",
    )
    return keep


def _run_cli(args: list[str], tmp: Path) -> tuple[int, dict[str, Any], str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(HARNESS), *args],
        cwd=tmp,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        env=_isolated_env(tmp),
    )
    rep = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
    return proc.returncode, rep, proc.stderr


def _build_nine_oracle_fixtures(base: Path) -> dict[str, Path]:
    questions = [
        {
            "question_no": str(i + 1),
            "max_score": 5,
            "expected_score": s,
            "page": 1,
            "crop_id": f"crop-{i + 1}",
            "bbox": [10, 10 + 70 * i, 230, 70 + 70 * i],
        }
        for i, s in enumerate([3, 0])
    ]
    manifest = [{"id": "SYNTHETIC", "questions": questions}]
    truth = {
        "SYNTHETIC": {
            "questions": [
                {
                    "question_no": q["question_no"],
                    "obtained_score": q["expected_score"],
                    "confidence": 0.99,
                    "crop_id": q["crop_id"],
                    "page": q["page"],
                    "bbox": q["bbox"],
                }
                for q in questions
            ]
        }
    }

    def rows(x: dict[str, Any]) -> list[dict[str, Any]]:
        return x["SYNTHETIC"]["questions"]

    wrong = deepcopy(truth)
    rows(wrong)[1]["obtained_score"] = 5

    swap = deepcopy(truth)
    for row, g in zip(rows(swap), reversed(questions)):
        row.update(crop_id=g["crop_id"], bbox=g["bbox"])

    swap_all = deepcopy(swap)
    for row, g in zip(rows(swap_all), reversed(questions)):
        row["obtained_score"] = g["expected_score"]

    dup = deepcopy(truth)
    rows(dup).insert(1, deepcopy(rows(wrong)[1]))

    no_score = deepcopy(truth)
    del rows(no_score)[1]["obtained_score"]

    manual = deepcopy(wrong)
    rows(manual)[1]["decision"] = "review_needed"

    cases = {
        "empty": ([], None),
        "missing_predictions": (manifest, None),
        "wrong_high_confidence": (manifest, wrong),
        "correct": (manifest, truth),
        "swapped_crops": (manifest, swap),
        "swapped_crops_and_scores": (manifest, swap_all),
        "duplicate_last_good": (manifest, dup),
        "missing_score_on_zero": (manifest, no_score),
        "wrong_but_held": (manifest, manual),
    }
    dirs: dict[str, Path] = {}
    for name, (gt, pred) in cases.items():
        d = base / name
        _write_json(d / "manifest.json", gt)
        if pred is not None:
            _write_json(d / "predictions.json", pred)
        dirs[name] = d
    return dirs


def test_legacy_cli_report_mode_and_builtin_remain_compatible(tmp_path: Path):
    """Lock legacy report-only & no-arg builtin behavior before testing strict gate."""
    # Built-in offline benchmark (no args)
    out_builtin = tmp_path / "builtin.json"
    code, rep, err = _run_cli(["--json-out", str(out_builtin)], tmp_path)
    assert code == 0, err
    assert rep["ok"] is True
    assert rep["mode"] == "builtin_offline_blind_benchmark"
    assert json.loads(out_builtin.read_text(encoding="utf-8")) == rep

    # Legacy 9 cases with --report-only and without --gate all preserve old fields & exit 0
    dirs = _build_nine_oracle_fixtures(tmp_path / "legacy_cases")
    for name, d in dirs.items():
        out_f = tmp_path / f"legacy_{name}.json"
        code, rep, err = _run_cli(["--dataset-dir", str(d), "--report-only", "--json-out", str(out_f)], tmp_path)
        assert code == 0, f"{name}: {err}"
        assert {"papers", "total_questions", "question_recall", "qno_alignment", "score_mae", "false_auto_confirms"} <= set(rep)
        assert json.loads(out_f.read_text(encoding="utf-8")) == rep


def test_strict_fixture_gate_matches_all_nine_oracle_cases(tmp_path: Path):
    """Verify exact alignment with Masterplan gate-oracle.json across all 9 cases."""
    dirs = _build_nine_oracle_fixtures(tmp_path / "gate_cases")
    expected = [
        ("empty", 2, "empty_manifest"),
        ("missing_predictions", 2, "predictions_file_missing"),
        ("wrong_high_confidence", 1, "score_error"),
        ("correct", 0, "passed"),
        ("swapped_crops", 1, "qno_region_mismatch"),
        ("swapped_crops_and_scores", 1, "qno_region_mismatch"),
        ("duplicate_last_good", 2, "duplicate_prediction"),
        ("missing_score_on_zero", 2, "missing_score"),
        ("wrong_but_held", 1, "score_error"),
    ]
    for name, exp_exit, exp_reason in expected:
        out_f = tmp_path / f"gate_{name}.json"
        code, rep, err = _run_cli(
            ["--gate", "--profile", "fixture", "--dataset-dir", str(dirs[name]), "--json-out", str(out_f), "--run-id", f"run-{name}"],
            tmp_path,
        )
        assert code == exp_exit, f"{name}: expected exit {exp_exit}, got {code}; rep={rep}; err={err}"
        assert rep["ok"] is (exp_exit == 0)
        assert rep["run_id"] == f"run-{name}"
        assert rep["profile"] == "fixture"
        assert rep["report_mode"] == "gate"
        assert rep["committed_auto_errors"] is None
        assert exp_reason in rep["reason_codes"], f"{name}: expected {exp_reason} in {rep['reason_codes']}"
        assert json.loads(out_f.read_text(encoding="utf-8")) == rep

        if name in ("swapped_crops", "swapped_crops_and_scores"):
            # Physical bboxes cover both GT slots (2/2), yet independent alignment MUST be 0/2!
            assert rep["metrics"]["physical_coverage"] == 1.0
            assert rep["metrics"]["independent_alignment"] == 0.0
        if name == "wrong_high_confidence":
            assert rep["high_confidence_score_errors"] == 1
            assert rep["metrics"]["matched_score_mae"] == 2.5
        if name == "correct":
            assert rep["metrics"]["independent_alignment"] == 1.0
            assert rep["metrics"]["matched_score_mae"] == 0.0
            assert rep["high_confidence_score_errors"] == 0


def test_shuffled_predictions_pass_and_empty_prediction_rows_fail_quality(tmp_path: Path):
    """Shuffled prediction order passes when spatial bboxes match; valid empty rows exit 1 (recall 0)."""
    qs = [
        {"question_no": "1", "max_score": 5, "expected_score": 3, "page": 1, "bbox": [10, 10, 200, 60]},
        {"question_no": "2", "max_score": 5, "expected_score": 0, "page": 1, "bbox": [10, 80, 200, 130]},
    ]
    d_shuf = tmp_path / "shuffled"
    _write_json(d_shuf / "manifest.json", [{"id": "P1", "questions": qs}])
    _write_json(
        d_shuf / "predictions.json",
        {
            "P1": {
                "questions": [
                    {"question_no": "2", "obtained_score": 0, "confidence": 0.99, "page": 1, "bbox": [10, 80, 200, 130]},
                    {"question_no": "1", "obtained_score": 3, "confidence": 0.99, "page": 1, "bbox": [10, 10, 200, 60]},
                ]
            }
        },
    )
    code, rep, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_shuf)], tmp_path)
    assert code == 0 and rep["ok"] is True
    assert rep["metrics"]["independent_alignment"] == 1.0

    # Valid predictions file with zero predicted items -> quality failure (exit 1), NOT contract error (2)
    d_none = tmp_path / "empty_preds"
    _write_json(d_none / "manifest.json", [{"id": "P1", "questions": qs}])
    _write_json(d_none / "predictions.json", {"P1": {"questions": []}})
    code2, rep2, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_none)], tmp_path)
    assert code2 == 1
    assert rep2["metrics"]["question_recall"] == 0.0
    assert "missing_prediction_items" in rep2["reason_codes"]


def test_v2_decision_events_and_cross_page_and_ambiguity_and_unverifiable_bbox(tmp_path: Path):
    """Test decision attribution, cross-page multi-region completeness, ambiguity, and missing bbox."""
    v2_manifest = {
        "schema_version": 2,
        "dataset_id": "v2-synth",
        "origin": "synthetic",
        "papers": [
            {
                "paper_id": "P1",
                "layout_kind": "free",
                "questions": [
                    {
                        "question_id": "q1",
                        "display_no": "1",
                        "slot_id": "s1",
                        "max_score": 10,
                        "expected_score": 4,
                        "required_regions": [
                            {"source_page_id": "p1", "normalized_bbox": [0.1, 0.7, 0.9, 0.95], "role": "answer", "fragment_index": 0},
                            {"source_page_id": "p2", "normalized_bbox": [0.1, 0.05, 0.9, 0.3], "role": "answer", "fragment_index": 1},
                        ],
                    }
                ],
            }
        ],
    }

    # 1) Wrong score held for teacher review -> score_error (exit 1) yet committed_auto_errors == 0
    d_held = tmp_path / "v2_held"
    _write_json(d_held / "manifest.json", v2_manifest)
    _write_json(
        d_held / "predictions.json",
        {
            "schema_version": 2,
            "predictions": [
                {
                    "prediction_id": "pr-1",
                    "paper_id": "P1",
                    "reported_no": "1",
                    "reported_slot_id": "s1",
                    "obtained_score": 10,
                    "confidence": 0.97,
                    "source_backend": "vision_vlm",
                    "regions": [
                        {"source_page_id": "p1", "normalized_bbox": [0.1, 0.7, 0.9, 0.95], "role": "answer", "fragment_index": 0},
                        {"source_page_id": "p2", "normalized_bbox": [0.1, 0.05, 0.9, 0.3], "role": "answer", "fragment_index": 1},
                    ],
                }
            ],
        },
    )
    _write_json(
        d_held / "decisions.json",
        [
            {
                "decision_id": "dec-1",
                "paper_id": "P1",
                "prediction_ids": ["pr-1"],
                "actor_kind": "system",
                "before": "pending",
                "after": "review_needed",
            }
        ],
    )
    c1, r1, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_held)], tmp_path)
    assert c1 == 1
    assert r1["high_confidence_score_errors"] == 1
    assert r1["committed_auto_errors"] == 0
    assert r1["decision_evidence_status"] == "complete"
    assert "score_error" in r1["reason_codes"]

    # 2) Same error auto-confirmed by system -> committed_auto_errors == 1 & violation emitted
    d_auto = tmp_path / "v2_auto"
    _write_json(d_auto / "manifest.json", v2_manifest)
    (d_auto / "predictions.json").write_text((d_held / "predictions.json").read_text(encoding="utf-8"), encoding="utf-8")
    _write_json(
        d_auto / "decisions.json",
        [
            {
                "decision_id": "dec-2",
                "paper_id": "P1",
                "prediction_ids": ["pr-1"],
                "actor_kind": "system",
                "before": "pending",
                "after": "confirmed",
            }
        ],
    )
    c2, r2, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_auto)], tmp_path)
    assert c2 == 1
    assert r2["committed_auto_errors"] == 1
    assert "committed_auto_error" in r2["reason_codes"]

    # 3) Cross-page question missing page-2 fragment -> fails with cross_page_incomplete
    d_cross = tmp_path / "v2_cross"
    _write_json(d_cross / "manifest.json", v2_manifest)
    _write_json(
        d_cross / "predictions.json",
        {
            "schema_version": 2,
            "predictions": [
                {
                    "prediction_id": "pr-1",
                    "paper_id": "P1",
                    "reported_no": "1",
                    "obtained_score": 4,
                    "confidence": 0.99,
                    "regions": [
                        {"source_page_id": "p1", "normalized_bbox": [0.1, 0.7, 0.9, 0.95], "role": "answer", "fragment_index": 0},
                    ],
                }
            ],
        },
    )
    c3, r3, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_cross)], tmp_path)
    assert c3 == 1
    assert "cross_page_incomplete" in r3["reason_codes"]

    # 4) Missing bbox (question_no only) -> exit 2 unverifiable_alignment
    d_nobox = tmp_path / "no_bbox"
    _write_json(d_nobox / "manifest.json", [{"id": "P1", "questions": [{"question_no": "1", "max_score": 5, "expected_score": 5}]}])
    _write_json(d_nobox / "predictions.json", {"P1": {"questions": [{"question_no": "1", "obtained_score": 5}]}})
    c4, r4, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_nobox)], tmp_path)
    assert c4 == 2
    assert "unverifiable_alignment" in r4["reason_codes"]

    # 5) Ambiguous overlapping predictions (top-2 IoU diff < 0.10) -> exit 1 ambiguous_region_match
    d_amb = tmp_path / "ambig"
    _write_json(
        d_amb / "manifest.json",
        [{"id": "P1", "layout_kind": "free", "questions": [{"question_no": "1", "max_score": 5, "expected_score": 5, "page": 1, "bbox": [0, 0, 100, 100]}]}],
    )
    _write_json(
        d_amb / "predictions.json",
        {
            "P1": {
                "questions": [
                    {"question_no": "1", "obtained_score": 5, "page": 1, "bbox": [0, 0, 96, 100]},
                    {"question_no": "2", "obtained_score": 5, "page": 1, "bbox": [4, 0, 100, 100]},
                ]
            }
        },
    )
    c5, r5, _ = _run_cli(["--gate", "--profile", "fixture", "--dataset-dir", str(d_amb)], tmp_path)
    assert c5 == 1
    assert "ambiguous_region_match" in r5["reason_codes"]


def test_release_profile_rejects_synthetic_and_requires_decisions_and_passes_real(tmp_path: Path):
    """Release gate MUST refuse synthetic inputs and missing decisions; valid real inputs pass."""
    dirs = _build_nine_oracle_fixtures(tmp_path / "rel_synth")
    c_s, r_s, _ = _run_cli(["--gate", "--profile", "release", "--dataset-dir", str(dirs["correct"])], tmp_path)
    assert c_s == 2
    assert r_s["verdict"] == "insufficient_real_evidence"
    assert "insufficient_real_evidence" in r_s["reason_codes"]

    # Real origin but missing decisions.json -> exit 2 missing_decision_events
    d_real = tmp_path / "real_set"
    _write_json(
        d_real / "manifest.json",
        {
            "schema_version": 2,
            "origin": "real",
            "papers": [
                {
                    "paper_id": "R1",
                    "questions": [
                        {
                            "question_id": "q1",
                            "display_no": "1",
                            "max_score": 5,
                            "expected_score": 5,
                            "required_regions": [{"source_page_id": "p1", "normalized_bbox": [0.1, 0.1, 0.5, 0.3], "role": "answer"}],
                        }
                    ],
                }
            ],
        },
    )
    _write_json(
        d_real / "predictions.json",
        {
            "schema_version": 2,
            "predictions": [
                {
                    "prediction_id": "pr-1",
                    "paper_id": "R1",
                    "reported_no": "1",
                    "obtained_score": 5,
                    "confidence": 0.99,
                    "source_backend": "omr_local",
                    "regions": [{"source_page_id": "p1", "normalized_bbox": [0.1, 0.1, 0.5, 0.3], "role": "answer"}],
                }
            ],
        },
    )
    th_file = tmp_path / "pilot_thresholds.json"
    _write_json(th_file, {"min_papers": 1, "min_questions": 1})

    c_nd, r_nd, _ = _run_cli(
        ["--gate", "--profile", "release", "--thresholds", str(th_file), "--dataset-dir", str(d_real)],
        tmp_path,
    )
    assert c_nd == 2
    assert "missing_decision_events" in r_nd["reason_codes"]

    # Add complete decision events -> release gate passes with exit 0!
    _write_json(
        d_real / "decisions.json",
        [{"decision_id": "d-1", "paper_id": "R1", "prediction_ids": ["pr-1"], "actor_kind": "system", "after": "confirmed"}],
    )
    c_ok, r_ok, _ = _run_cli(
        ["--gate", "--profile", "release", "--thresholds", str(th_file), "--dataset-dir", str(d_real)],
        tmp_path,
    )
    assert c_ok == 0
    assert r_ok["ok"] is True
    assert r_ok["committed_auto_errors"] == 0
    assert r_ok["dataset_origin"] == "real"


def test_cli_parse_errors_and_invalid_thresholds_exit_2(tmp_path: Path):
    """Conflicting flags, unknown profiles, missing dataset-dir, or missing thresholds exit 2."""
    for bad_args in (
        ["--gate"],
        ["--gate", "--report-only", "--dataset-dir", str(tmp_path)],
        ["--gate", "--profile", "unknown", "--dataset-dir", str(tmp_path)],
        ["--profile", "fixture"],
    ):
        code, _rep, _err = _run_cli(bad_args, tmp_path)
        assert code == 2, f"Expected exit 2 for {bad_args}, got {code}"

    # Nonexistent thresholds file -> exit 2 with structured JSON report
    code_t, rep_t, _ = _run_cli(
        ["--gate", "--profile", "fixture", "--dataset-dir", str(tmp_path), "--thresholds", str(tmp_path / "missing.json")],
        tmp_path,
    )
    assert code_t == 2
    assert "invalid_thresholds" in rep_t["reason_codes"]


def test_release_decisions_must_cover_exact_set_and_contract(tmp_path):
    """Synthetic records with a declared origin exercise the release branch only."""
    from app.services.blind_eval_gate import evaluate_blind_gate
    folder = tmp_path / "simulated"
    policy = tmp_path / "limits.json"
    _write_json(policy, {"min_papers": 1, "min_questions": 2})
    gt, predictions, events = [], [], []
    for k in ("1", "2"):
        region = {"source_page_id": k, "page_digest": "sim-" + k, "normalized_bbox": [0, 0, .5, .5]}
        gt.append(dict(question_id=k, display_no=k, max_score=5, expected_score=3, slot_id=k, required_regions=[region]))
        predictions.append(dict(paper_id="p", prediction_id="r"+k, reported_no=k, reported_slot_id=k,
                                obtained_score=3, source_backend="omr_local", regions=[region.copy()]))
        events.append(dict(decision_id="d"+k, actor_kind="system", after="confirmed",
                           paper_id="p", prediction_ids=["r"+k]))
    _write_json(folder / "manifest.json", {"origin": "real", "papers": [dict(paper_id="p", questions=gt)]})
    _write_json(folder / "run_manifest.json", {"engine_requested": "example-request"})
    def gate(rows):
        _write_json(folder / "predictions.json", {"predictions": predictions})
        _write_json(folder / "decisions.json", rows)
        return evaluate_blind_gate(folder, profile="release", thresholds_path=policy)

    for rows in ([{}], events[:1], [None], events * 2, [events[0], {**events[1], "prediction_ids": ["other"]}],
                 [events[0], {**events[1], "paper_id": "foreign"}],
                 [events[0], {**events[1], "decision_id": "d1"}]):
        report, code = gate(rows)
        assert code == 2 and report["decision_evidence_status"] != "complete"
    report, code = gate(events)
    assert code == 0 and report["evaluated_backend"] == "omr_local"
    assert report["metrics"]["auto_confirm_coverage"] == 1
    predictions[0]["reported_slot_id"] = None
    assert gate(events)[1] != 0
    predictions[0]["reported_slot_id"] = "1"
    predictions[0]["regions"][0]["page_digest"] = "foreign"
    assert gate(events)[1] != 0
    predictions[0]["regions"][0]["page_digest"] = "sim-1"
    predictions[0]["obtained_score"] = 2.9
    assert gate(events)[1] == 1
    held = [{**events[0], "after": "review_needed"}, events[1]]
    report, code = gate(held)
    assert code == 0 and report["metrics"]["auto_confirm_coverage"] == 0
    assert report["metrics"]["auto_confirm_question_coverage"] == .5
    predictions[0]["obtained_score"] = 5
    assert gate(held)[0]["metrics"]["false_full_credits"] == 1
    predictions[0]["regions"][0]["fragment_index"] = "bad"
    assert gate(held)[1] == 2
    for overrides in ({"fixed_iou_min": "bad"}, {"score_tolerance": -1}, {"min_papers": False},
                      {"require_real_origin": False}, {"require_decision_events": False}):
        _write_json(policy, overrides)
        assert "invalid_thresholds" in gate(held)[0]["reason_codes"]
