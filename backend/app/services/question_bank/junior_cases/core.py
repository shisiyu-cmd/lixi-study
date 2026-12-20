"""每道独立母题用一个知识点编号定位，数据组编号保持可复现。"""

from collections.abc import Callable

COUNT = 200
CASES: dict[str, tuple[int, str, Callable[[int, int, int], str]]] = {}


def case(code: str, book: int, title: str):
    def register(fn):
        if code in CASES:
            raise ValueError(f"综合题编号冲突 {code}")
        CASES[code] = (book, title, fn)
        return fn

    return register


def material(code: str, number: int):
    if not 1 <= number <= COUNT:
        raise ValueError("组号超出范围")
    # 73 与 200 互质，依次换组时同时改变多个条件，且遍历所有 10×5×4 组。
    idx = (number - 1) * 73 % COUNT
    _, _, fn = CASES[code]
    stem, *rows = fn(idx % 10, idx // 10 % 5, idx // 50).splitlines()
    parts = [line.split("|") for line in rows]
    if not stem or len(parts) != 3 or any(len(p) != 4 or not all(p) for p in parts):
        raise ValueError(f"三问综合题格式错误 {code} 第 {number} 组")
    return stem, parts
