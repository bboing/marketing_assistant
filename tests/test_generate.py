import io

import pytest
from pydantic import ValidationError

from app.generate.pptx_builder import DeckSpec, build


def test_build_deck_roundtrip():
    from pptx import Presentation
    spec = DeckSpec.model_validate({
        "title": "11월 월간 보고", "subtitle": "프라엘",
        "slides": [
            {"title": "요약", "bullets": ["강남 매출 32% 증가", "홍대 20% 감소"]},
            {"title": "매장별 매출", "table": {"columns": ["매장", "10월", "11월"],
                                          "rows": [["강남", 100, 132], ["홍대", 50, 40]]},
             "note": "근거: 매출.xlsx 시트 '11월'"},
        ]})
    prs = Presentation(io.BytesIO(build(spec)))
    slides = list(prs.slides)
    assert len(slides) == 3
    assert slides[1].shapes.title.text == "요약"
    table = next(s for s in slides[2].shapes if s.has_table).table
    assert table.cell(1, 2).text == "132"
    assert "매출.xlsx" in slides[2].notes_slide.notes_text_frame.text


def test_spec_limits():
    with pytest.raises(ValidationError):
        DeckSpec.model_validate({"title": "x", "slides": []})


CHARTS = {"c1": {"type": "bar", "title": "매장별 매출", "categories": ["강남", "홍대"],
                 "series": [{"name": "10월", "values": [100, 50]}, {"name": "11월", "values": [132, None]}]},
          "c2": {"type": "pie", "title": "비중", "categories": ["강남", "홍대"],
                 "series": [{"name": "11월", "values": [132, 40]}]},
          "c3": {"type": "line", "title": "추이", "categories": ["10월", "11월"],
                 "series": [{"name": "강남", "values": [100, 132]}]}}


def test_chart_slides_are_native_editable_charts_with_the_computed_values():
    from pptx import Presentation
    from pptx.enum.chart import XL_CHART_TYPE
    spec = DeckSpec.model_validate({"title": "보고", "slides": [
        {"title": "매장별", "chart": "c1", "bullets": ["강남 증가"], "note": "근거: 매출.xlsx"},
        {"title": "비중", "chart": "c2"}, {"title": "추이", "chart": "c3"}]})
    prs = Presentation(io.BytesIO(build(spec, charts=CHARTS)))
    got = [next(sh for sh in sl.shapes if sh.has_chart).chart for sl in list(prs.slides)[1:]]
    assert [c.chart_type for c in got] == [XL_CHART_TYPE.COLUMN_CLUSTERED, XL_CHART_TYPE.PIE,
                                           XL_CHART_TYPE.LINE_MARKERS]
    bar = got[0]
    assert list(bar.plots[0].categories) == ["강남", "홍대"]
    assert [(s.name, list(s.values)) for s in bar.plots[0].series] == [("10월", [100.0, 50.0]),
                                                                       ("11월", [132.0, None])]
    assert bar.has_legend and not got[2].has_legend and got[1].has_legend
    texts = [sh.text_frame.text for sh in list(prs.slides)[1].shapes if sh.has_text_frame]
    assert any("강남 증가" in t for t in texts)


def test_unknown_chart_id_is_rejected_before_building():
    spec = DeckSpec.model_validate({"title": "x", "slides": [{"title": "a", "chart": "c9"}]})
    with pytest.raises(ValueError, match="없는 차트 번호: c9"):
        build(spec, charts=CHARTS)


def test_table_and_chart_cannot_share_a_slide():
    with pytest.raises(ValidationError):
        DeckSpec.model_validate({"title": "x", "slides": [
            {"title": "a", "chart": "c1", "table": {"columns": ["a"], "rows": [[1]]}}]})
