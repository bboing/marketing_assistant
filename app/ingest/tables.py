"""격자(grid) → 정규화된 표.

다단 헤더는 "상위 > 하위" 경로로 펴서 열 이름에 싣는다(값이 어느 헤더 아래인지 잃지 않기 위해).
MVP 범위: 위쪽 제목행 + 헤더 1~3행 + 데이터행 구조. 한 시트에 표가 여럿이거나 행 방향 헤더가
중첩된 시트는 실제 샘플 확보 후 다룬다.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime

_NUM_RE = re.compile(r"^-?\d{1,3}(,\d{3})*(\.\d+)?$|^-?\d+(\.\d+)?$")
_PCT_RE = re.compile(r"^[-+]?\d+(\.\d+)?\s*%$")
# 소계·합계 행은 표에서 뺀다 — 남겨 두면 SUM 이 이중으로 잡힌다(값은 나머지 행에서 다시 계산된다)
_TOTAL_WORDS = {"소계", "합계", "총계", "총합계", "계", "total", "subtotal", "grand total", "sum"}


@dataclass
class Table:
    name: str
    locator: str
    columns: list[str]
    types: list[str]                      # "DOUBLE" | "VARCHAR"
    rows: list[list] = field(default_factory=list)


def to_number(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if _NUM_RE.match(s):
            return float(s.replace(",", ""))
    return None


def _clean(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _trim(grid: list[list]) -> list[list]:
    rows = [[_clean(c) for c in r] for r in grid]
    rows = [r for r in rows if any(c is not None for c in r)]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [None] * (width - len(r)) for r in rows]
    keep = [j for j in range(width) if any(r[j] is not None for r in rows)]
    return [[r[j] for j in keep] for r in rows]


def normalize(grid: list[list], name: str, locator: str, max_header: int = 3,
              captions: list[str] | None = None) -> Table | None:
    rows = _trim(grid)
    if len(rows) < 2:
        return None
    width = len(rows[0])

    # 제목·설명행: 맨 위에서 칸이 드문드문 찬 행("기간: …", "단위: …"). 표 너비의 1/3 이하만 찬 행으로 본다.
    sparse = max(1, width // 3)
    titles = list(captions or [])       # 표 위에 따로 떨어져 있던 제목·설명 줄
    while width > 1 and len(rows) > 2 and sum(c is not None for c in rows[0]) <= sparse:
        titles.append(" ".join(str(c) for c in rows[0] if c is not None))
        rows = rows[1:]

    # 각주행: 맨 아래에서 칸 하나만 찬 행("※ …", "출처: …")은 데이터가 아니다
    while width > 1 and len(rows) > 2 and sum(c is not None for c in rows[-1]) == 1:
        rows = rows[:-1]

    # 헤더 깊이: 첫 숫자 행 앞까지(최대 max_header). 숫자 행을 못 만나면(글자만 있는 표) 1행으로 본다 —
    # 그러지 않으면 글자 표의 데이터행이 헤더로 빨려 들어간다.
    depth = 1
    for i, r in enumerate(rows[:max_header + 1]):
        if any(to_number(c) is not None for c in r):
            depth = max(1, i)
            break
    depth = max(1, min(depth, max_header, len(rows) - 1))

    header = [list(r) for r in rows[:depth]]
    for r in header[:-1]:                 # 상위 헤더는 병합 셀 전제 → 오른쪽으로 채움
        last = None
        for j, c in enumerate(r):
            if c is None:
                r[j] = last
            else:
                last = c

    columns, seen = [], {}
    for j in range(width):
        parts = []
        for r in header:
            p = None if r[j] is None else str(r[j])
            if p and (not parts or parts[-1] != p):
                parts.append(p)
        col = " > ".join(parts) or f"col{j + 1}"
        seen[col] = seen.get(col, 0) + 1
        columns.append(col if seen[col] == 1 else f"{col}_{seen[col]}")

    data = rows[depth:]
    kept = [r for r in data if not any(isinstance(c, str) and c.strip().lower() in _TOTAL_WORDS for c in r)]
    dropped = len(data) - len(kept)
    if kept:
        data = kept
    else:                                 # 전부 합계 행뿐이면 버리지 않는다
        dropped = 0

    types = []
    for j in range(width):
        vals = [r[j] for r in data if r[j] is not None]
        if vals and all(isinstance(v, str) and _PCT_RE.match(v.strip()) for v in vals):
            types.append("PCT")
        else:
            types.append("DOUBLE" if vals and all(to_number(v) is not None for v in vals) else "VARCHAR")

    def conv(v, ty):
        if v is None:
            return None
        if ty == "PCT":
            return float(v.strip().rstrip("%").strip())
        return to_number(v) if ty == "DOUBLE" else str(v)

    out = [[conv(r[j], types[j]) for j in range(width)] for r in data]
    columns = [c + " (%)" if ty == "PCT" and "%" not in c else c for c, ty in zip(columns, types)]
    types = ["DOUBLE" if ty == "PCT" else ty for ty in types]

    full_name = " / ".join([name] + titles) if titles else name
    if dropped:
        full_name += f" (소계·합계 행 {dropped}개 제외)"
    return Table(name=full_name, locator=locator, columns=columns, types=types, rows=out)


def split_blocks(grid: list[list]) -> list[list[list]]:
    """빈 행을 경계로 시트를 덩어리로 나눈다. 한 시트에 표가 위아래로 여러 개 놓인 경우를 위한 것."""
    blocks, cur = [], []
    for r in grid:
        if any(_clean(c) is not None for c in r):
            cur.append(r)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


def _looks_tabular(block: list[list]) -> bool:
    """이웃한 두 줄이 같은 열 2개 이상을 함께 채우고 있으면 표로 본다.
    제목 줄("리포트명")과 설명 줄("기간: …    단위: …")은 채운 열이 서로 어긋나므로 걸러진다."""
    cols = [{j for j, c in enumerate(r) if _clean(c) is not None} for r in block]
    return any(len(a & b) >= 2 for a, b in zip(cols, cols[1:]))


def normalize_sheet(grid: list[list], name: str, locator: str) -> list[Table]:
    """시트 하나 → 표 여러 개. 표가 되지 못한 덩어리(제목·설명 줄)는 바로 다음 표의 제목으로 붙인다."""
    tables, pending = [], []
    for block in split_blocks(grid):
        # 표가 아닌 덩어리(제목·설명·각주)는 표로 만들지 않고 다음 표의 제목으로 넘긴다.
        t = normalize(block, name=name, locator=locator, captions=pending) if _looks_tabular(block) else None
        if t is None:
            pending += [" ".join(str(_clean(c)) for c in r if _clean(c) is not None) for r in block]
            continue
        pending = []
        tables.append(t)
    if len(tables) > 1:
        for i, t in enumerate(tables, 1):
            t.locator = f"{locator} 표 {i}"
    return tables


def table_to_text(table: Table, rows_per_chunk: int = 20) -> list[str]:
    """검색용 텍스트. 각 값에 헤더 경로를 붙여 '열: 값' 으로 풀어 쓴다."""
    chunks = []
    for i in range(0, len(table.rows), rows_per_chunk):
        lines = [f"[표] {table.name}"]
        for r in table.rows[i:i + rows_per_chunk]:
            cells = [f"{c}: {_fmt(v)}" for c, v in zip(table.columns, r) if v is not None]
            lines.append("; ".join(cells))
        chunks.append("\n".join(lines))
    return chunks


def _fmt(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)
