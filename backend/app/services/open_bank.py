"""Local open-bank search, O(1) node-code inverted index, and clean-solved sampler."""

import gzip
import json
import logging
import random
import re
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1] / "seeds/open_bank"
SOURCES = {
    "理析原创": ("理析学情", "", "原创精讲"),
    "ARC-ZH": (
        "Clark 等 · AI2 / chris0809 译",
        "https://huggingface.co/datasets/chris0809/arc-easy-zh",
        "CC BY-SA 4.0",
    ),
    "K12": (
        "zhenliuu",
        "https://huggingface.co/datasets/zhenliuu/k12-multidisciplinary",
        "商用授权未确认",
    ),
    "GAOKAO-Bench": (
        "OpenLMLab",
        "https://github.com/OpenLMLab/GAOKAO-Bench",
        "Apache-2.0",
    ),
    "GAOKAO-MM": ("OpenMOSS", "https://github.com/OpenMOSS/GAOKAO-MM", "Apache-2.0"),
    "C-MHChem": (
        "AI4Chem",
        "https://huggingface.co/datasets/AI4Chem/C-MHChem-Benchmark-Chinese-Middle-high-school-Chemistry-Test",
        "MIT",
    ),
    "CMID": (
        "Mxode",
        "https://huggingface.co/datasets/Mxode/CMID-Chinese_Math_Instruct_Dataset",
        "CC BY-SA 4.0",
    ),
}
LABELS = {
    "essay_multi_part": "综合解答题",
    "single_choice": "单项选择题",
    "multi_choice": "多项选择题",
    "blank": "填空题",
}


def _entry(row):
    text = " ".join(
        [
            row["id"],
            row["code"],
            row.get("paper", ""),
            row.get("case_title", ""),
            row["stem"],
            *row["choices"],
            *(p["prompt"] for p in row.get("sub_questions", [])),
        ]
    )
    return row, "".join(text.casefold().split())


_CORRUPT_PACK_ERRORS = (
    OSError,
    gzip.BadGzipFile,
    EOFError,
    zlib.error,
    json.JSONDecodeError,
    UnicodeDecodeError,
    KeyError,
    TypeError,
    ValueError,
)


def _root_key() -> str:
    return str(Path(ROOT).resolve())


def clear_caches() -> None:
    """Clear all open-bank in-process caches (useful after updating pack files on disk)."""
    for fn in (
        _load_index_for_root,
        _load_manifest_for_root,
        _index_buckets_for_root,
        _load_pack_for_root,
        _code_index_for_root,
        _clean_solved_index_for_root,
    ):
        fn.cache_clear()


def _read_gzip_jsonl(path: Path) -> tuple[str, dict[str, tuple[dict[str, Any], str]]]:
    """Read an external .jsonl.gz pack, classifying known missing/empty/corrupt states without swallowing unknown errors."""
    entries = {}
    source = "K12" if path.name.startswith("K12-") else path.name.removesuffix(".jsonl.gz")
    try:
        with gzip.open(path, "rt", encoding="utf8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict) or not all(
                    isinstance(row.get(k), str) and row[k].strip()
                    for k in ("id", "stage", "subject", "source", "stem", "question_kind")
                ):
                    raise ValueError("missing or invalid fields")
                # Some bundled papers legitimately have no curriculum mapping (code="").
                if not isinstance(row.get("code"), str) or row["source"] != source:
                    raise ValueError("invalid node or source")
                if not isinstance(row.get("choices"), list) or not isinstance(row.get("sub_questions", []), list):
                    raise ValueError("invalid choices or sub-questions")
                if row["id"] in entries:
                    raise ValueError("duplicate question id")
                # Build privately. A bad nested prompt must discard this pack, not the local bank.
                entries[row["id"]] = _entry(row)
    except FileNotFoundError:
        return "missing", {}
    except _CORRUPT_PACK_ERRORS as exc:
        logger.warning("Open-bank pack %s is unusable (%s)", path.name, type(exc).__name__)
        return "corrupt", {}
    return ("ok" if entries else "empty"), entries


@lru_cache(maxsize=4)
def _load_manifest_for_root(root_str: str) -> tuple[str, dict[str, Any]]:
    path = Path(root_str) / "K12.json"
    if not path.exists():
        return "missing", {}
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if not isinstance(data, dict) or not isinstance(data.get("packs"), dict):
            raise ValueError("K12.json missing packs object")
        packs = data["packs"]
    except FileNotFoundError:
        return "missing", {}
    except _CORRUPT_PACK_ERRORS as exc:
        logger.warning("Open-bank K12 manifest %s is corrupt: %s", path, exc)
        return "corrupt", {}
    if not packs:
        return "empty", {}
    return "ok", packs


def _manifest() -> dict[str, Any]:
    return _load_manifest_for_root(_root_key())[1]


@lru_cache(maxsize=4)
def _load_index_for_root(root_str: str) -> tuple[dict[str, tuple[dict[str, Any], str]], dict[str, tuple[str, int]]]:
    from app.services.question_bank.concept_checks import review_checks
    from app.services.question_bank.science_caps import review_rows

    root_path = Path(root_str)
    index: dict[str, tuple[dict[str, Any], str]] = {}
    pack_states: dict[str, tuple[str, int]] = {}
    for row in (*review_rows(), *review_checks()):
        if row["id"] in index:
            raise ValueError(f"重复原创题号 {row['id']}")
        index[row["id"]] = _entry(row)
    for source in SOURCES:
        if source in ("K12", "理析原创"):
            continue
        state, rows = _read_gzip_jsonl(root_path / (source + ".jsonl.gz"))
        if not rows.keys().isdisjoint(index):
            pack_states[source] = ("corrupt", 0)
            continue
        pack_states[source] = (state, len(rows))
        index.update(rows)
    return index, pack_states


def _index():
    return _load_index_for_root(_root_key())[0]


@lru_cache(maxsize=4)
def _index_buckets_for_root(root_str: str) -> dict[tuple[str, str], list[tuple[dict, str]]]:
    buckets: dict[tuple[str, str], list[tuple[dict, str]]] = {}
    for entry in _load_index_for_root(root_str)[0].values():
        row = entry[0]
        key = (row["stage"], row["subject"])
        buckets.setdefault(key, []).append(entry)
    return buckets


def _index_buckets():
    return _index_buckets_for_root(_root_key())


@lru_cache(maxsize=16)
def _load_pack_for_root(root_str: str, prefix: str) -> tuple[str, dict[str, tuple[dict[str, Any], str]]]:
    m_state, manifest = _load_manifest_for_root(root_str)
    if m_state in ("missing", "corrupt"):
        return m_state, {}
    if m_state == "empty" or prefix not in manifest:
        # Check if pack file itself is corrupt/present even when omitted from K12.json
        p_file = Path(root_str) / f"K12-{prefix}.jsonl.gz"
        if p_file.exists():
            st, rows = _read_gzip_jsonl(p_file)
            if st == "corrupt":
                return "corrupt", {}
        return ("empty" if m_state == "empty" else "missing"), {}
    return _read_gzip_jsonl(Path(root_str) / f"K12-{prefix}.jsonl.gz")


def _pack(prefix: str):
    return _load_pack_for_root(_root_key(), prefix)[1]


def _prefix(stage, subject):
    return ("J" if stage == "junior" else "S") + subject[0].upper()


_pack_snapshot = None


def _refresh_packs(root: Path) -> None:
    """Invalidate cached missing/corrupt states when a local pack is replaced in place."""
    global _pack_snapshot
    try:
        snapshot = (root, tuple(sorted((p.name, st.st_size, st.st_mtime_ns)
                                      for p in root.iterdir() if p.name.endswith((".jsonl.gz", ".json"))
                                      for st in (p.stat(),))))
    except OSError:
        snapshot = (root, ())
    if _pack_snapshot != snapshot:
        clear_caches()
        _pack_snapshot = snapshot


def inspect_open_bank_status(stage: str | None = None, subject: str | None = None) -> dict[str, Any]:
    """Return structured, honest status of optional external open-bank packs without crashing local replacement."""
    root_str = _root_key()
    _refresh_packs(Path(root_str))
    _, pack_states = _load_index_for_root(root_str)
    m_state, _manifest_map = _load_manifest_for_root(root_str)

    ready_packs: list[str] = []
    empty_packs: list[str] = []
    missing_packs: list[str] = []
    corrupt_packs: list[str] = []
    external_rows = 0

    for src, (st, cnt) in pack_states.items():
        external_rows += cnt
        if st == "ok":
            ready_packs.append(src)
        elif st == "empty":
            empty_packs.append(src)
        elif st == "corrupt":
            corrupt_packs.append(src)
        else:
            missing_packs.append(src)

    if stage and subject:
        pref = _prefix(stage, subject)
        k_st, k_entries = _load_pack_for_root(root_str, pref)
        k_name = f"K12-{pref}"
        external_rows += len(k_entries)
        if k_st == "ok":
            ready_packs.append(k_name)
        elif k_st == "empty":
            empty_packs.append(k_name)
        elif k_st == "corrupt":
            corrupt_packs.append(k_name)
        else:
            missing_packs.append(k_name)
    else:
        if m_state == "ok":
            ready_packs.append("K12")
        elif m_state == "empty":
            empty_packs.append("K12")
        elif m_state == "corrupt":
            corrupt_packs.append("K12")
        else:
            missing_packs.append("K12")

    available = len(ready_packs) > 0 and external_rows > 0
    if available and not missing_packs and not corrupt_packs and not empty_packs:
        status = "ready"
        reason_code = None
        message = None
    elif available:
        status = "partial"
        reason_code = None
        message = None
    elif corrupt_packs:
        status = "corrupt"
        reason_code = "open_bank_corrupt"
        message = (
            f"所选本地外部题包已损坏（{', '.join(corrupt_packs)}），已拒绝静默改用其他题源。"
            "请修复题包或取消勾选「联动本地题包」后继续使用本地内置题库换题。"
        )
    elif empty_packs and not missing_packs:
        status = "empty"
        reason_code = "open_bank_empty"
        message = (
            "所选本地外部题包当前为空（0 道外部题），已拒绝静默改用其他题源。"
            "请补充题包或取消勾选「联动本地题包」后继续使用本地内置题库换题。"
        )
    else:
        status = "missing"
        reason_code = "open_bank_missing"
        message = (
            "当前环境未安装可选外部题包（.jsonl.gz 缺失），已拒绝静默改用其他题源。"
            "请安装外部题包，或取消勾选「联动本地题包」后继续使用本地内置题库换题。"
        )

    return {
        "status": status,
        "available": available,
        "external_row_count": external_rows,
        "ready_packs": ready_packs,
        "empty_packs": empty_packs,
        "missing_packs": missing_packs,
        "corrupt_packs": corrupt_packs,
        "reason_code": reason_code,
        "message": message,
    }


@lru_cache(maxsize=16)
def _code_index_for_root(root_str: str, stage: str, subject: str) -> dict[str, list[tuple[dict[str, Any], str]]]:
    """O(1) inverted index mapping 252-node code -> list of (row, search_text) across ALL packs."""
    by_code: dict[str, list[tuple[dict[str, Any], str]]] = {}
    prefix = _prefix(stage, subject)
    for pool in (_index_buckets_for_root(root_str).get((stage, subject), ()), _load_pack_for_root(root_str, prefix)[1].values()):
        for row, text in pool:
            if row.get("subject") != subject or row.get("stage") != stage:
                continue
            cd = str(row.get("code") or "").strip().upper()
            if cd:
                by_code.setdefault(cd, []).append((row, text))
    return by_code


def _code_index(stage: str, subject: str) -> dict[str, list[tuple[dict[str, Any], str]]]:
    return _code_index_for_root(_root_key(), stage, subject)


def _is_clean_solved_row(row: dict[str, Any], required_kind: str | None = None) -> bool:
    """Strict quality gate for automatic retrieval or candidate suggestions from the 107k bank.

    Requires complete solution, valid stem LaTeX parity, and format-verified options/answers.
    """
    from app.services.variants import choice_identity, value as _eval_val

    qk = str(row.get("question_kind") or "")
    if required_kind and qk != required_kind:
        return False
    stem = str(row.get("stem") or "").strip()
    sol = str(row.get("solution") or "").strip()
    if len(stem) < 10 or len(sol) < 12 or stem.count("$") % 2 != 0:
        return False
    key = str(row.get("key") or "").strip().upper()
    choices = row.get("choices") or []

    if qk == "single_choice":
        if len(choices) != 4 or key not in ("A", "B", "C", "D"):
            return False
        norm_opts = [str(c).strip() for c in choices]
        if any(not o for o in norm_opts) or len(set(map(choice_identity, norm_opts))) != 4:
            return False
        return True

    if qk == "multi_choice":
        if len(choices) != 4 or not (2 <= len(key) <= 4 and set(key) <= set("ABCD") and len(set(key)) == len(key)):
            return False
        norm_opts = [str(c).strip() for c in choices]
        if any(not o for o in norm_opts) or len(set(map(choice_identity, norm_opts))) != 4:
            return False
        return True

    if qk == "blank":
        raw_k = str(row.get("key") or "").strip()
        if not raw_k or len(raw_k) > 32:
            return False
        try:
            v = _eval_val(raw_k)
            return bool(getattr(v, "is_real", False))
        except Exception:
            return False

    if qk == "essay_multi_part":
        subs = row.get("sub_questions") or []
        return bool(subs) and all(
            isinstance(s, dict) and str(s.get("prompt") or "").strip() and str(s.get("answer") or "").strip()
            for s in subs
        )

    return False


@lru_cache(maxsize=16)
def _clean_solved_index_for_root(root_str: str, stage: str, subject: str) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Cached O(1) index: code -> question_kind -> list of clean solved rows."""
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for code, entries in _code_index_for_root(root_str, stage, subject).items():
        for row, _ in entries:
            if _is_clean_solved_row(row):
                qk = str(row.get("question_kind") or "")
                out.setdefault(code, {}).setdefault(qk, []).append(row)
    return out


def _clean_solved_index(stage: str, subject: str) -> dict[str, dict[str, list[dict[str, Any]]]]:
    return _clean_solved_index_for_root(_root_key(), stage, subject)


def code_stats(stage: str, subject: str) -> dict[str, Any]:
    """Return per-node question counts (total, solved, clean_solved) for the requested scope."""
    by_code = _code_index(stage, subject)
    clean_map = _clean_solved_index(stage, subject)
    nodes_out: dict[str, dict[str, int]] = {}
    total_rows = 0
    total_solved = 0
    total_clean = 0
    for code, entries in by_code.items():
        tot = len(entries)
        sol = sum(1 for row, _ in entries if str(row.get("solution") or "").strip())
        cln = sum(len(v) for v in clean_map.get(code, {}).values())
        nodes_out[code] = {"total": tot, "solved": sol, "clean_solved": cln}
        total_rows += tot
        total_solved += sol
        total_clean += cln
    return {
        "stage": stage,
        "subject": subject,
        "mapped_nodes": len(nodes_out),
        "total": total_rows,
        "solved": total_solved,
        "clean_solved": total_clean,
        "by_code": nodes_out,
    }


def count_clean_open_bank(
    stage: str,
    subject: str,
    code: str,
    question_kind: str,
    *,
    external_only: bool = False,
) -> int:
    """Fast O(1) count of clean solved open-bank items matching (stage, subject, code, question_kind)."""
    cd = str(code or "").strip().upper()
    rows = _clean_solved_index(stage, subject).get(cd, {}).get(question_kind, ())
    if external_only:
        return sum(1 for r in rows if r.get("source") != "理析原创")
    return len(rows)


def format_open_bank_item(
    row: dict[str, Any],
    node: Any,
    points: int,
    tier: str = "medium",
) -> dict[str, Any]:
    """Convert a clean open-bank row into a full PaperItem dict with clear review provenance."""
    from app.services.variants import _scale_sub_questions, book_of

    ref = str(row["id"])
    src = str(row.get("source") or "K12")
    author, url, license_name = SOURCES.get(src, (src, "", "开源题包"))
    if src == "理析原创":
        note = f"{ref} · 理析原创"
    else:
        note = f"{ref} · {author} · {license_name}（整理） {url}".strip()
        if src in ("CMID", "ARC-ZH"):
            note += " https://creativecommons.org/licenses/by-sa/4.0/"

    qk = str(row.get("question_kind") or "single_choice")
    choices = list(row.get("choices") or [])
    key = str(row.get("key") or "").strip()
    if qk == "multi_choice":
        key = "".join(sorted(key.upper()))
    elif qk == "single_choice":
        key = key.upper()

    is_orig = src == "理析原创"
    item: dict[str, Any] = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "book": book_of(node),
        "points": int(points),
        "tier": tier if tier in ("basic", "medium", "hard") else "medium",
        "external_id": ref,
        "source_note": note,
        "provider": f"open-bank:{src}",
        "stem": str(row["stem"]).strip(),
        "choices": choices,
        "key": key,
        "solution": str(row.get("solution") or "").strip(),
        "unit": "",
        "rubric": [],
        "question_kind": qk,
        "partial_credit": qk == "multi_choice",
        "kind": "manual" if qk == "essay_multi_part" else ("choice" if choices else "number"),
        "verified": is_orig,
        "needs_teacher_review": not is_orig,
    }
    if qk == "essay_multi_part" and row.get("sub_questions"):
        subs = _scale_sub_questions(row["sub_questions"], int(points))
        item["sub_questions"] = subs
        item["tier"] = "hard"
        item["rubric"] = [
            {"name": f"{s.get('label', '')} {r['name']}".strip()[:120], "points": int(r["points"])}
            for s in subs
            for r in (s.get("rubric") or [])
        ]
    if "png" in row:
        item["figure_svg"] = _figure(row)
        item["figure_caption"] = ""
    return item


def sample_clean_open_bank_items(
    node: Any,
    question_kind: str,
    *,
    points: int = 5,
    tier: str = "medium",
    exclude_stem_families: set[str] | None = None,
    limit: int = 3,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    """Sample up to `limit` clean, solved, code-matched PaperItems from the 107k open bank."""
    from app.services.variants import stem_family

    cd = str(getattr(node, "code", "") or "").strip().upper()
    rows = _clean_solved_index(node.stage, node.subject).get(cd, {}).get(question_kind, [])
    if not rows:
        return []
    blocked = set(exclude_stem_families or ())
    r = rng or random.Random()
    # Prefer original / vetted non-K12 sources first when available, then shuffle within bucket
    orig_rows = [row for row in rows if row.get("source") == "理析原创"]
    ext_rows = [row for row in rows if row.get("source") != "理析原创"]
    if len(orig_rows) > 1:
        orig_rows = list(orig_rows)
        r.shuffle(orig_rows)
    if len(ext_rows) > 1:
        # Sample a bounded shuffled slice when a node has thousands of K12 rows so lookup stays <1ms
        if len(ext_rows) > 120:
            ext_rows = r.sample(ext_rows, 120)
        else:
            ext_rows = list(ext_rows)
            r.shuffle(ext_rows)

    out: list[dict[str, Any]] = []
    for row in (*orig_rows, *ext_rows):
        if len(out) >= limit:
            break
        sf = stem_family(str(row.get("stem") or ""))
        if not sf or sf in blocked:
            continue
        blocked.add(sf)
        out.append(format_open_bank_item(row, node, points=points, tier=tier))
    return out


def search(
    subject,
    stage,
    q="",
    source="",
    kind="",
    year=None,
    offset=0,
    limit=10,
    solved=False,
    series="",
    code="",
):
    series_prefix = {"inquiry": "LI:", "variants": "LJ:", "classic": "LX:"}.get(series)
    words = q.casefold().split()
    code_norm = str(code or "").strip().upper()
    counts = Counter()
    total = 0
    page = []
    if code_norm:
        pools = [_code_index(stage, subject).get(code_norm, ())]
    else:
        prefix = _prefix(stage, subject)
        pools = [_index_buckets().get((stage, subject), ())]
        if not series_prefix and not year and kind not in ("essay_multi_part", "blank"):
            pools.append(_pack(prefix).values())
    for pool in pools:
        for row, text in pool:
            if row["subject"] != subject or row["stage"] != stage:
                continue
            if code_norm and str(row.get("code") or "").strip().upper() != code_norm:
                continue
            if series_prefix and not row["id"].startswith(series_prefix):
                continue
            if (kind and row["question_kind"] != kind) or (
                year and row.get("year") != year
            ):
                continue
            if solved and not row.get("solution"):
                continue
            if not all(word in text for word in words):
                continue
            counts[row["source"]] += 1
            if source and row["source"] != source:
                continue
            if offset <= total < offset + limit:
                page.append(row)
            total += 1
    return {
        "total": total,
        "counts": counts,
        "sources": SOURCES,
        "items": page,
        "size": len(_index()) + sum(x["count"] for x in _manifest().values()),
        "open_bank_status": inspect_open_bank_status(stage, subject),
    }


def _figure(row):
    # Only embed the validated local PNG, never markup supplied by a client.
    w, h = int(row["width"]), int(row["height"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{row["png"]}"/></svg>'
    )


def junior_variant(code: str, number: int):
    from app.services.question_bank.junior_cases import CASES, COUNT
    from app.services.question_bank.science_caps import junior_row

    if code not in CASES or not 1 <= number <= COUNT:
        raise HTTPException(422, "综合题编号或组号不存在")
    return junior_row(code, number)


def _resolve(ref: str, exam):
    if not isinstance(ref, str):
        raise HTTPException(422, "题源编号不存在")
    match = re.fullmatch(r"LJ:(J[BCP]-[0-9]{2}):([0-9]{3})", ref)
    if match:
        return junior_variant(match[1], int(match[2]))
    pool = _pack(_prefix(exam.stage, exam.subject)) if ref.startswith("K12:") else _index()
    if ref not in pool:
        raise HTTPException(422, "题源编号不存在")
    return pool[ref][0]


def insert_reviewed(items, entry, node, exam, points):
    ref = entry["external_id"]
    r = _resolve(ref, exam)
    if (exam.subject, exam.stage) != (r["subject"], r["stage"]):
        raise HTTPException(422, "网络题的学科、学段必须与当前试卷一致")
    if any(
        it.get("external_id") == ref
        or (it["stem"] == r["stem"] and it.get("choices", []) == r["choices"])
        for it in items
    ):
        raise HTTPException(409, "此题已在试卷中")
    if entry.get("confirmed") is not True:
        raise HTTPException(422, "请先核对题目、答案及知识点")
    kind = r["question_kind"]
    raw_key = str(entry.get("reviewed_key", "")).strip()
    if kind == "essay_multi_part" and points < len(r["sub_questions"]):
        raise HTTPException(422, "总分不能少于小问数")
    if kind == "blank":
        from app.services.variants import value as _eval_val

        key = raw_key
        if not key or len(key) > 64:
            raise HTTPException(422, "答案格式不符合题型")
        try:
            parsed_val = _eval_val(key)
            if not getattr(parsed_val, "is_real", False):
                raise ValueError("not real")
        except Exception:
            raise HTTPException(422, "答案格式不符合题型")
    else:
        key = raw_key.upper()
        pattern = {
            "essay_multi_part": "",
            "single_choice": "[A-D]",
            "multi_choice": "[A-D]{2,4}",
        }
        if not re.fullmatch(pattern[kind], key) or (
            kind == "multi_choice" and len(set(key)) != len(key)
        ):
            raise HTTPException(422, "答案格式不符合题型")
        if kind == "multi_choice":
            key = "".join(sorted(key))
    author, url, license_name = SOURCES[r["source"]]
    note = f"{ref} · {author} · {license_name}（整理） {url}"
    if r["source"] == "理析原创":
        note = f"{ref} · 理析原创"
    if r["source"] in ("CMID", "ARC-ZH"):
        note += " https://creativecommons.org/licenses/by-sa/4.0/"
    item = {
        "node": node.id,
        "code": node.code,
        "name": node.name,
        "module": node.module,
        "points": points,
        "external_id": ref,
        "source_note": note,
        "stem": r["stem"],
        "choices": r["choices"],
        "key": key,
        "solution": r.get("solution", "") if key == r["key"] else "",
        "unit": "",
        "rubric": [],
        "question_kind": kind,
        "partial_credit": kind == "multi_choice",
        "kind": "choice" if r["choices"] else "number",
        "verified": False,
    }
    if kind == "essay_multi_part":
        item.update(kind="manual", tier="hard", sub_questions=r["sub_questions"])
    if "png" in r:
        item.update(figure_svg=_figure(r), figure_caption="")
    for i in reversed(range(len(items))):
        old = items[i]
        old_kind = old.get("question_kind") or (
            "single_choice" if old.get("choices") else None
        )
        if old_kind == kind and old.get("section"):
            item["section"] = old["section"]
            items.insert(i + 1, item)
            return
    item["section"] = "补充题 · " + LABELS[kind]
    items.append(item)
