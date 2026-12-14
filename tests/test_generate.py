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
