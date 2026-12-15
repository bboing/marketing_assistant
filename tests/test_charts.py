import json

import pytest

from app import charts

COLS = ["매장", "10월", "11월"]
ROWS = [["강남", 28260, 33804], ["홍대", 22185, 21033], ["본점", 19766, 23360.5]]


def test_bar_with_two_value_columns_becomes_two_series():
    out = charts.build("bar", "매장별 매출", COLS, ROWS, "매장", ["10월", "11월"])
    assert out["data"] == {"categories": ["강남", "홍대", "본점"],
                           "series": [{"name": "10월", "values": [28260, 22185, 19766]},
                                      {"name": "11월", "values": [33804, 21033, 23360.5]}]}
    spec = out["spec"]
    assert spec["mark"]["type"] == "bar" and spec["encoding"]["xOffset"]["field"] == "series"
    assert {"x": "강남", "series": "11월", "value": 33804} in spec["data"]["values"]
    assert len(spec["data"]["values"]) == 6


def test_single_series_has_no_color_channel_and_titles_the_axis():
    spec = charts.build("line", "추이", COLS, ROWS, "매장", ["11월"])["spec"]
    assert "color" not in spec["encoding"] and spec["encoding"]["y"]["title"] == "11월"
    assert spec["mark"]["type"] == "line"


def test_series_column_pivots_long_results_in_row_order():
    cols = ["월", "채널", "매출"]
    rows = [["2026-10", "올리브영", 10], ["2026-10", "자사몰", 7], ["2026-11", "올리브영", 12]]
    data = charts.build("bar", "t", cols, rows, "월", ["매출"], "채널")["data"]
    assert data == {"categories": ["2026-10", "2026-11"],
                    "series": [{"name": "올리브영", "values": [10, 12]},
                               {"name": "자사몰", "values": [7, None]}]}     # 없는 조합은 빈칸


def test_spec_is_built_here_only_inline_data_and_brand_style():
    spec = charts.build("bar", "t", COLS, ROWS, "매장", ["11월"])["spec"]
    text = json.dumps(spec, ensure_ascii=False)
    assert set(spec["data"]) == {"values"}                    # 외부에서 불러오는 데이터 없음
    assert '"url"' not in text and "href" not in text
    assert spec["config"] is charts.BRAND_CONFIG              # 스타일은 항상 같은 템플릿
    assert spec["config"]["range"]["category"][0] == "#6d28d9"


def test_pie_rules():
    spec = charts.build("pie", "비중", COLS, ROWS, "매장", ["11월"])["spec"]
    assert spec["mark"]["type"] == "arc" and spec["encoding"]["theta"]["field"] == "value"
    with pytest.raises(charts.ChartError, match="하나만"):
        charts.build("pie", "t", COLS, ROWS, "매장", ["10월", "11월"])
    with pytest.raises(charts.ChartError, match="음수"):
        charts.build("pie", "t", ["a", "v"], [["x", 5], ["y", -1]], "a", ["v"])
    many = [[f"k{i}", i] for i in range(charts.MAX_PIE_SLICES + 1)]
    with pytest.raises(charts.ChartError, match="조각"):
        charts.build("pie", "t", ["a", "v"], many, "a", ["v"])


@pytest.mark.parametrize("kwargs,msg", [
    (dict(x="없는열", y=["11월"]), "없는 열"),
    (dict(x="매장", y=[]), "y 열"),
    (dict(x="매장", y=["매장"]), "서로 다른"),
    (dict(x="매장", y=["10월", "11월"], series="매장"), "서로 다른"),
])
def test_bad_column_choices_are_explained(kwargs, msg):
    with pytest.raises(charts.ChartError, match=msg):
        charts.build("bar", "t", COLS, ROWS, **kwargs)


def test_non_numeric_value_column_is_rejected():
    with pytest.raises(charts.ChartError, match="숫자가 아닙니다"):
        charts.build("bar", "t", ["매장", "담당"], [["강남", "김"]], "매장", ["담당"])


def test_duplicate_categories_ask_for_group_by():
    rows = [["강남", 1], ["강남", 2]]
    with pytest.raises(charts.ChartError, match="GROUP BY"):
        charts.build("bar", "t", ["매장", "v"], rows, "매장", ["v"])
    with pytest.raises(charts.ChartError, match="GROUP BY"):
        charts.build("bar", "t", ["매장", "채널", "v"], [["강남", "a", 1], ["강남", "a", 2]], "매장", ["v"], "채널")


def test_size_limits_and_empty_results():
    many = [[f"k{i}", i] for i in range(charts.MAX_CATEGORIES + 1)]
    with pytest.raises(charts.ChartError, match="가로축 항목"):
        charts.build("bar", "t", ["a", "v"], many, "a", ["v"])
    wide_cols = ["a"] + [f"v{i}" for i in range(charts.MAX_SERIES + 1)]
    with pytest.raises(charts.ChartError, match="계열"):
        charts.build("bar", "t", wide_cols, [["x"] + [1] * (charts.MAX_SERIES + 1)], "a", wide_cols[1:])
    with pytest.raises(charts.ChartError, match="비어"):
        charts.build("bar", "t", ["a", "v"], [], "a", ["v"])
    with pytest.raises(charts.ChartError, match="숫자 값이 없습니다"):
        charts.build("bar", "t", ["a", "v"], [["x", None]], "a", ["v"])
    with pytest.raises(charts.ChartError, match="지원하는 차트"):
        charts.build("heatmap", "t", ["a", "v"], [["x", 1]], "a", ["v"])


def test_nulls_nan_and_long_labels_are_handled():
    rows = [["가" * 200, 1.0], [None, float("nan")], [2026.0, 3]]
    out = charts.build("bar", "t", ["a", "v"], rows, "a", ["v"])
    cats = out["data"]["categories"]
    assert len(cats[0]) == charts.MAX_LABEL_CHARS and cats[1] == "(빈 값)" and cats[2] == "2026"
    assert out["data"]["series"][0]["values"] == [1.0, None, 3]
    assert len(out["spec"]["data"]["values"]) == 2            # 빈 값은 점으로 그리지 않는다
