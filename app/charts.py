"""차트: SQL 결과 → Vega-Lite 명세(화면) + 범주·계열 데이터(PPT 기본 차트).

모델은 차트 종류와 어느 열을 어디에 놓을지만 정한다. 값은 전부 `run_sql` 과 같은 경로의 계산 결과에서
서버가 채운다 — "숫자는 계산 결과에서만" 원칙이 차트에도 그대로 선다.
명세는 여기서만 만든다(모델이 쓴 명세를 받지 않는다). 그래서 외부 주소에서 데이터를 불러오는 식의
Vega-Lite 기능이 섞여 들어올 길이 없고, 회사 스타일(BRAND_CONFIG)이 모든 차트에 똑같이 붙는다.
"""

CHART_TYPES = ("bar", "line", "pie")
MAX_CATEGORIES = 60          # 가로축 항목 수. 넘으면 SQL 에서 더 묶으라고 돌려보낸다
MAX_PIE_SLICES = 12
MAX_SERIES = 6
MAX_LABEL_CHARS = 60
NUMBER_FORMAT = ",.2~f"      # 55,000 · 31.74 · 0.5 — 천 단위 쉼표, 소수는 둘째 자리까지(불필요한 0 은 뗀다)

# 프라엘 화면과 같은 색·글꼴. 모든 차트에 그대로 합쳐진다(모델이 바꿀 수 없다).
PALETTE = ["#6d28d9", "#2b1a2b", "#861990", "#b79ae8", "#d82424", "#766d79"]
FONT = ("'Pretendard Variable', Pretendard, -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', "
        "'Noto Sans KR', 'Malgun Gothic', sans-serif")
BRAND_CONFIG = {
    "font": FONT,
    "background": None,
    "view": {"stroke": None},
    "range": {"category": PALETTE},
    "mark": {"color": PALETTE[0]},            # 계열이 하나일 때의 기본색(지정하지 않으면 라이브러리 기본 파랑)
    "point": {"color": PALETTE[0], "filled": True},
    "title": {"anchor": "start", "fontSize": 15, "fontWeight": 600, "color": "#2b1a2b", "offset": 14},
    "axis": {"labelColor": "#766d79", "titleColor": "#766d79", "titleFontWeight": 400, "labelFontSize": 12,
             "titleFontSize": 12, "gridColor": "#ececf0", "domainColor": "#dddbe3", "tickColor": "#dddbe3",
             "labelLimit": 140},
    "legend": {"labelColor": "#2b1a2b", "titleColor": "#766d79", "labelFontSize": 12, "orient": "bottom",
               "symbolType": "circle"},
    "bar": {"cornerRadiusEnd": 3},
    "line": {"strokeWidth": 2.5},
    "arc": {"stroke": "#ffffff", "strokeWidth": 2},
}


class ChartError(ValueError):
    pass


def _label(v) -> str:
    if v is None:
        return "(빈 값)"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)[:MAX_LABEL_CHARS]


def _number(v, col: str):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ChartError(f"'{col}' 열은 숫자가 아닙니다. y 에는 수치 열(합계·건수 등)을 지정하세요.")
    if v != v or v in (float("inf"), float("-inf")):       # NaN·무한대는 그릴 수 없다
        return None
    return v


def shape(columns: list[str], rows: list[list], x: str, y: list[str], series: str = "") -> dict:
    """SQL 결과를 {categories, series:[{name, values}]} 로 바꾼다. 값 순서는 결과 행 순서를 따른다."""
    idx = {c: i for i, c in enumerate(columns)}
    missing = [c for c in [x, *y, *([series] if series else [])] if c not in idx]
    if missing:
        raise ChartError(f"SQL 결과에 없는 열: {', '.join(missing)}. 결과 열: {', '.join(columns)}")
    if not y:
        raise ChartError("y 열을 하나 이상 지정하세요.")
    if len(set(y)) != len(y) or x in y or (series and (series == x or series in y)):
        raise ChartError("x · y · series 에는 서로 다른 열을 지정하세요.")
    if series and len(y) != 1:
        raise ChartError("series 열을 쓸 때는 y 열을 하나만 지정하세요.")
    if not rows:
        raise ChartError("SQL 결과가 비어 있어 그릴 값이 없습니다.")

    cats: list[str] = []
    seen = set()
    for r in rows:
        c = _label(r[idx[x]])
        if c not in seen:
            seen.add(c)
            cats.append(c)
    pos = {c: i for i, c in enumerate(cats)}

    if series:
        names: list[str] = []
        table: dict[str, list] = {}
        filled = set()
        for r in rows:
            name, c = _label(r[idx[series]]), _label(r[idx[x]])
            if name not in table:
                names.append(name)
                table[name] = [None] * len(cats)
            if (name, c) in filled:
                raise ChartError(f"'{c}' · '{name}' 조합이 여러 행입니다. SQL 에서 GROUP BY 로 한 행씩 집계하세요.")
            filled.add((name, c))
            table[name][pos[c]] = _number(r[idx[y[0]]], y[0])
        out = [{"name": n, "values": table[n]} for n in names]
    else:
        if len(cats) != len(rows):
            raise ChartError(f"'{x}' 값이 겹치는 행이 있습니다. SQL 에서 GROUP BY 로 한 행씩 집계하세요.")
        out = [{"name": col, "values": [_number(r[idx[col]], col) for r in rows]} for col in y]

    if len(out) > MAX_SERIES:
        raise ChartError(f"계열이 {len(out)}개입니다. {MAX_SERIES}개 이하로 줄이세요(상위 항목만 고르거나 묶기).")
    if len(cats) > MAX_CATEGORIES:
        raise ChartError(f"가로축 항목이 {len(cats)}개입니다. {MAX_CATEGORIES}개 이하가 되도록 SQL 에서 묶거나 상위만 고르세요.")
    if not any(v is not None for s in out for v in s["values"]):
        raise ChartError("그릴 수 있는 숫자 값이 없습니다.")
    return {"categories": cats, "series": out}


def build(kind: str, title: str, columns: list[str], rows: list[list],
          x: str, y: list[str], series: str = "") -> dict:
    """{"data": {categories, series}, "spec": Vega-Lite 명세}"""
    if kind not in CHART_TYPES:
        raise ChartError(f"지원하는 차트는 {', '.join(CHART_TYPES)} 입니다.")
    title = (title or "").strip()[:120]
    data = shape(columns, rows, x, y, series)
    cats, ser = data["categories"], data["series"]
    multi = len(ser) > 1

    if kind == "pie":
        if multi:
            raise ChartError("원 차트는 값 열 하나만 그립니다. y 를 하나만 지정하고 series 는 비우세요.")
        if len(cats) > MAX_PIE_SLICES:
            raise ChartError(f"원 차트 조각이 {len(cats)}개입니다. {MAX_PIE_SLICES}개 이하로 줄이거나 막대 차트를 쓰세요.")
        if any(v is not None and v < 0 for v in ser[0]["values"]):
            raise ChartError("원 차트에는 음수를 그릴 수 없습니다. 막대 차트를 쓰세요.")

    values = [{"x": c, "series": s["name"], "value": v}
              for s in ser for c, v in zip(cats, s["values"]) if v is not None]
    y_title = None if multi else ser[0]["name"]
    tooltip = [{"field": "x", "type": "nominal", "title": x},
               *([{"field": "series", "type": "nominal", "title": series or "항목"}] if multi else []),
               {"field": "value", "type": "quantitative", "title": y_title or "값", "format": NUMBER_FORMAT}]
    color = {"field": "series", "type": "nominal", "sort": None, "title": None}

    if kind == "pie":
        mark = {"type": "arc", "outerRadius": 120}
        encoding = {"theta": {"field": "value", "type": "quantitative", "stack": True},
                    "color": {"field": "x", "type": "nominal", "sort": None, "title": x},
                    "order": {"field": "value", "type": "quantitative", "sort": "descending"}}
    else:
        x_enc = {"field": "x", "type": "nominal", "sort": None, "title": x,
                 "axis": {"labelAngle": 0 if len(cats) <= 8 else -40}}
        y_enc = {"field": "value", "type": "quantitative", "title": y_title, "axis": {"format": NUMBER_FORMAT}}
        if kind == "bar":
            mark = {"type": "bar"}
            encoding = {"x": x_enc, "y": y_enc}
            if multi:
                encoding["xOffset"] = {"field": "series", "sort": None}
                encoding["color"] = color
        else:
            mark = {"type": "line", "point": {"size": 50}}
            encoding = {"x": x_enc, "y": y_enc}
            if multi:
                encoding["color"] = color
    encoding["tooltip"] = tooltip

    spec = {"$schema": "https://vega.github.io/schema/vega-lite/v6.json",
            "title": title or None, "width": "container", "height": 300,
            "data": {"values": values}, "mark": mark, "encoding": encoding,
            "config": BRAND_CONFIG}
    return {"data": data, "spec": spec}
