"""파일 → 텍스트 블록 + 정규화된 표. 지원: .xlsx .docx .pptx (MVP)."""
import io
import os
from dataclasses import dataclass, field

from app.ingest.tables import Table, normalize, normalize_sheet

MAX_SHEET_ROWS = 5000


@dataclass
class Block:
    text: str
    locator: str


@dataclass
class ParsedDoc:
    blocks: list[Block] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    merge_blocks: bool = True            # False 면 블록 하나가 곧 청크(슬라이드처럼 위치가 근거인 경우)


class UnsupportedFile(ValueError):
    pass


def parse(filename: str, data: bytes) -> ParsedDoc:
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".xlsx":
        return _xlsx(data)
    if ext == ".docx":
        return _docx(data)
    if ext == ".pptx":
        return _pptx(data)
    raise UnsupportedFile(f"지원하지 않는 형식입니다: {ext or '(확장자 없음)'}")


def _xlsx(data: bytes) -> ParsedDoc:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), data_only=True)   # 수식은 저장된 계산값으로 읽는다
    doc = ParsedDoc()
    for ws in wb.worksheets:
        grid = [list(r) for r in ws.iter_rows(max_row=MAX_SHEET_ROWS, values_only=True)]
        for rng in ws.merged_cells.ranges:                  # 병합 셀 → 범위 전체에 값 채움
            if rng.min_row > len(grid):
                continue
            v = grid[rng.min_row - 1][rng.min_col - 1]
            for i in range(rng.min_row - 1, min(rng.max_row, len(grid))):
                for j in range(rng.min_col - 1, min(rng.max_col, len(grid[i]))):
                    grid[i][j] = v
        doc.tables += normalize_sheet(grid, name=ws.title, locator=f"시트 '{ws.title}'")
    return doc


def _docx(data: bytes) -> ParsedDoc:
    from docx import Document

    d = Document(io.BytesIO(data))
    doc = ParsedDoc()
    for i, p in enumerate(d.paragraphs, 1):
        if p.text.strip():
            doc.blocks.append(Block(p.text.strip(), f"문단 {i}"))
    for i, tb in enumerate(d.tables, 1):
        grid = [[c.text for c in row.cells] for row in tb.rows]
        t = normalize(grid, name=f"표 {i}", locator=f"표 {i}")
        if t:
            doc.tables.append(t)
    return doc


def _pptx(data: bytes) -> ParsedDoc:
    from pptx import Presentation

    prs = Presentation(io.BytesIO(data))
    doc = ParsedDoc(merge_blocks=False)   # 슬라이드를 묶으면 근거가 엉뚱한 슬라이드 번호로 찍힌다
    for i, slide in enumerate(prs.slides, 1):
        texts, n_table = [], 0
        for shape in slide.shapes:
            if getattr(shape, "has_table", False) and shape.has_table:
                n_table += 1
                grid = [[c.text for c in row.cells] for row in shape.table.rows]
                t = normalize(grid, name=f"슬라이드 {i} 표 {n_table}", locator=f"슬라이드 {i}")
                if t:
                    doc.tables.append(t)
            elif shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape.text_frame.text.strip())
        if texts:
            doc.blocks.append(Block("\n".join(texts), f"슬라이드 {i}"))
    return doc


def chunk_blocks(blocks: list[Block], max_chars: int = 800) -> list[Block]:
    """인접 블록을 max_chars 까지 묶는다. 위치는 묶인 범위로 적는다("문단 3~7")."""
    out, buf, first, last = [], [], None, None

    def flush():
        if buf:
            loc = first if first == last else f"{first}~{last.split()[-1]}"
            out.append(Block("\n".join(buf), loc))

    for b in blocks:
        if buf and sum(len(x) for x in buf) + len(b.text) > max_chars:
            flush()
            buf, first = [], None
        if first is None:
            first = b.locator
        last = b.locator
        buf.append(b.text)
    flush()
    return out
