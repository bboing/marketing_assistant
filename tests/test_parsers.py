import io

import pytest

from app.ingest import parsers


def _xlsx_bytes():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "11월"
    ws.append(["매장", "10월", None, "11월", None])
    ws.append([None, "수량", "매출", "수량", "매출"])
    ws.append(["강남", 10, 100, 12, 132])
    ws.merge_cells("B1:C1")
    ws.merge_cells("D1:E1")
    ws.merge_cells("A1:A2")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_merged_header():
    doc = parsers.parse("매출.xlsx", _xlsx_bytes())
    t = doc.tables[0]
    assert t.locator == "시트 '11월'"
    assert t.columns == ["매장", "10월 > 수량", "10월 > 매출", "11월 > 수량", "11월 > 매출"]
    assert t.rows == [["강남", 10.0, 100.0, 12.0, 132.0]]


def test_docx_paragraphs_and_table():
    from docx import Document
    d = Document()
    d.add_paragraph("11월 프로모션 회의록")
    tb = d.add_table(rows=2, cols=2)
    tb.cell(0, 0).text, tb.cell(0, 1).text = "항목", "금액"
    tb.cell(1, 0).text, tb.cell(1, 1).text = "샘플링", "300"
    buf = io.BytesIO()
    d.save(buf)
    doc = parsers.parse("회의록.docx", buf.getvalue())
    assert doc.blocks[0].text == "11월 프로모션 회의록"
    assert doc.tables[0].rows == [["샘플링", 300.0]]


def test_pptx_slide_text():
    from pptx import Presentation
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "프로모션 결과"
    s.placeholders[1].text = "전월 대비 매출 증가"
    buf = io.BytesIO()
    prs.save(buf)
    doc = parsers.parse("결과.pptx", buf.getvalue())
    assert doc.blocks[0].locator == "슬라이드 1"
    assert "프로모션 결과" in doc.blocks[0].text


def test_unsupported():
    with pytest.raises(parsers.UnsupportedFile):
        parsers.parse("a.hwp", b"x")


def test_chunk_blocks_records_merged_range():
    blocks = [parsers.Block("a" * 500, "문단 1"), parsers.Block("b" * 400, "문단 2"),
              parsers.Block("c" * 10, "문단 3")]
    out = parsers.chunk_blocks(blocks, max_chars=800)
    assert [b.locator for b in out] == ["문단 1", "문단 2~3"]


def test_pptx_slides_are_not_merged():
    from pptx import Presentation
    prs = Presentation()
    for title in ("강남", "홍대"):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
    buf = io.BytesIO()
    prs.save(buf)
    doc = parsers.parse("a.pptx", buf.getvalue())
    assert doc.merge_blocks is False
    assert [(b.locator, b.text) for b in doc.blocks] == [("슬라이드 1", "강남"), ("슬라이드 2", "홍대")]
