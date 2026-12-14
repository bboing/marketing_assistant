"""구조화된 명세(JSON) → .pptx. 모델은 내용만 정하고, 배치는 템플릿이 정한다."""
import io

from pydantic import BaseModel, Field


class TableSpec(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=10)
    rows: list[list] = Field(max_length=20)


class SlideSpec(BaseModel):
    title: str = Field(max_length=120)
    bullets: list[str] = Field(default_factory=list, max_length=8)
    table: TableSpec | None = None
    note: str = ""                       # 발표자 메모 — 근거(파일·시트)를 적는 자리


class DeckSpec(BaseModel):
    title: str = Field(max_length=120)
    subtitle: str = ""
    slides: list[SlideSpec] = Field(min_length=1, max_length=20)


def build(spec: DeckSpec, template: str = "") -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation(template) if template else Presentation()
    cover = prs.slides.add_slide(prs.slide_layouts[0])
    cover.shapes.title.text = spec.title
    if len(cover.placeholders) > 1:
        cover.placeholders[1].text = spec.subtitle

    for s in spec.slides:
        slide = prs.slides.add_slide(prs.slide_layouts[5 if s.table else 1])
        slide.shapes.title.text = s.title
        if s.table:
            n_rows, n_cols = len(s.table.rows) + 1, len(s.table.columns)
            w = prs.slide_width - Inches(1)
            shape = slide.shapes.add_table(n_rows, n_cols, Inches(0.5), Inches(1.6), w,
                                           Inches(0.4) * n_rows)
            for j, c in enumerate(s.table.columns):
                shape.table.cell(0, j).text = str(c)
            for i, row in enumerate(s.table.rows, 1):
                for j in range(n_cols):
                    v = row[j] if j < len(row) else ""
                    shape.table.cell(i, j).text = "" if v is None else str(v)
            if s.bullets:
                box = slide.shapes.add_textbox(Inches(0.5), Inches(1.6) + Inches(0.4) * n_rows
                                               + Inches(0.2), w, Inches(1))
                box.text_frame.text = "\n".join(f"• {b}" for b in s.bullets)
                for p in box.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(14)
        else:
            tf = slide.placeholders[1].text_frame
            tf.text = s.bullets[0] if s.bullets else ""
            for b in s.bullets[1:]:
                tf.add_paragraph().text = b
        if s.note:
            slide.notes_slide.notes_text_frame.text = s.note

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
