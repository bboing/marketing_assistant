"""구조화된 명세(JSON) → .pptx. 모델은 내용만 정하고, 배치는 템플릿이 정한다."""
import io

from pydantic import BaseModel, Field, model_validator

# 차트 계열 색 — 화면 차트와 같은 순서(app/charts.py PALETTE)
_SERIES_RGB = ["6D28D9", "2B1A2B", "861990", "B79AE8", "D82424", "766D79"]


class TableSpec(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=10)
    rows: list[list] = Field(max_length=20)


class SlideSpec(BaseModel):
    title: str = Field(max_length=120)
    bullets: list[str] = Field(default_factory=list, max_length=8)
    table: TableSpec | None = None
    chart: str | None = Field(default=None, max_length=8)   # create_chart 가 돌려준 차트 번호(c1…)
    note: str = ""                       # 발표자 메모 — 근거(파일·시트)를 적는 자리

    @model_validator(mode="after")
    def _one_visual(self):
        if self.table and self.chart:
            raise ValueError("한 슬라이드에는 표와 차트 중 하나만 넣을 수 있습니다. 슬라이드를 나누세요.")
        return self


class DeckSpec(BaseModel):
    title: str = Field(max_length=120)
    subtitle: str = ""
    slides: list[SlideSpec] = Field(min_length=1, max_length=20)


def _add_chart(prs, slide, chart: dict, bullets: list[str]):
    """편집 가능한 파워포인트 기본 차트로 넣는다(그림이 아니다 — 받은 사람이 값·서식을 고칠 수 있다)."""
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt

    kind = {"bar": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE_MARKERS,
            "pie": XL_CHART_TYPE.PIE}[chart["type"]]
    data = CategoryChartData()
    data.categories = chart["categories"]
    for s in chart["series"]:
        data.add_series(s["name"], s["values"])
    top, w = Inches(1.5), prs.slide_width - Inches(1)
    h = prs.slide_height - top - Inches(1.6 if bullets else 0.5)
    obj = slide.shapes.add_chart(kind, Inches(0.5), top, w, h, data).chart
    obj.has_title = False                                   # 제목은 슬라이드 제목이 맡는다
    obj.font.size = Pt(12)
    multi = len(chart["series"]) > 1
    obj.has_legend = multi or chart["type"] == "pie"
    if obj.has_legend:
        obj.legend.position = XL_LEGEND_POSITION.BOTTOM
        obj.legend.include_in_layout = False
    if chart["type"] != "pie":
        labels = obj.value_axis.tick_labels                 # 55000 → 55,000
        labels.number_format, labels.number_format_is_linked = "#,##0.##", False
    if chart["type"] == "pie":
        for i, _ in enumerate(chart["categories"]):
            fill = obj.plots[0].series[0].points[i].format.fill
            fill.solid()
            fill.fore_color.rgb = RGBColor.from_string(_SERIES_RGB[i % len(_SERIES_RGB)])
    else:
        for i, ser in enumerate(obj.plots[0].series):
            rgb = RGBColor.from_string(_SERIES_RGB[i % len(_SERIES_RGB)])
            if chart["type"] == "bar":
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = rgb
            else:
                ser.format.line.color.rgb = rgb
                ser.format.line.width = Pt(2.25)
    if bullets:
        box = slide.shapes.add_textbox(Inches(0.5), top + h + Inches(0.1), w, Inches(1.3))
        box.text_frame.word_wrap = True
        box.text_frame.text = "\n".join(f"• {b}" for b in bullets)
        for p in box.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(14)


def build(spec: DeckSpec, template: str = "", charts: dict | None = None) -> bytes:
    """charts: {차트 번호: {type, title, categories, series:[{name, values}]}} — 이번 질의에서 만든 차트."""
    from pptx import Presentation
    from pptx.util import Inches, Pt

    charts = charts or {}
    unknown = sorted({s.chart for s in spec.slides if s.chart and s.chart not in charts})
    if unknown:
        raise ValueError(f"없는 차트 번호: {', '.join(unknown)}. create_chart 로 먼저 만든 뒤 그 번호를 쓰세요.")
    prs = Presentation(template) if template else Presentation()
    cover = prs.slides.add_slide(prs.slide_layouts[0])
    cover.shapes.title.text = spec.title
    if len(cover.placeholders) > 1:
        cover.placeholders[1].text = spec.subtitle

    for s in spec.slides:
        slide = prs.slides.add_slide(prs.slide_layouts[5 if (s.table or s.chart) else 1])
        slide.shapes.title.text = s.title
        if s.chart:
            _add_chart(prs, slide, charts[s.chart], s.bullets)
        elif s.table:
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
