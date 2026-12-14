from app.ingest.tables import normalize, table_to_text, to_number


def test_to_number():
    assert to_number("1,234") == 1234.0
    assert to_number(" 12.5 ") == 12.5
    assert to_number(True) is None
    assert to_number("12월") is None


def test_single_header():
    t = normalize([["매장", "매출"], ["강남", "1,200"], ["홍대", 800]], "S", "시트 'S'")
    assert t.columns == ["매장", "매출"]
    assert t.types == ["VARCHAR", "DOUBLE"]
    assert t.rows == [["강남", 1200.0], ["홍대", 800.0]]


def test_title_and_two_level_header():
    grid = [
        ["11월 채널별 실적", None, None, None, None],
        [None, None, None, None, None],
        ["매장", "10월", "10월", "11월", "11월"],      # 병합 셀은 파서가 이미 채워서 넘긴다
        [None, "수량", "매출", "수량", "매출"],
        ["강남", 10, 100, 12, 132],
        ["홍대", 5, 50, 4, 40],
    ]
    t = normalize(grid, "실적", "시트 '실적'")
    assert t.name == "실적 / 11월 채널별 실적"
    assert t.columns == ["매장", "10월 > 수량", "10월 > 매출", "11월 > 수량", "11월 > 매출"]
    assert t.rows[0] == ["강남", 10.0, 100.0, 12.0, 132.0]


def test_upper_header_forward_fill_and_dedupe():
    grid = [["구분", "A", None], ["구분", "x", "x"], ["가", 1, 2]]
    t = normalize(grid, "S", "L")
    assert t.columns == ["구분", "A > x", "A > x_2"]


def test_text_only_table_keeps_data_rows():
    grid = [["항목", "담당", "기한"], ["체험존 설치", "매장운영", "12/09"], ["쿠폰 발송", "CRM", "12/10"]]
    t = normalize(grid, "표 1", "표 1")
    assert t.columns == ["항목", "담당", "기한"]
    assert len(t.rows) == 2 and t.rows[0][0] == "체험존 설치"


def test_trailing_footnote_row_is_dropped():
    grid = [["매장", "매출"], ["강남", 100], ["홍대", 50], ["※ 가상 데이터", None]]
    t = normalize(grid, "S", "L")
    assert t.rows == [["강남", 100.0], ["홍대", 50.0]]
    assert t.types == ["VARCHAR", "DOUBLE"]


def test_empty_or_tiny_grid():
    assert normalize([], "S", "L") is None
    assert normalize([["only header"]], "S", "L") is None


def test_table_to_text_carries_header_path():
    t = normalize([["매장", "11월", "11월"], [None, "수량", "매출"], ["강남", 12, 132]], "S", "L")
    text = table_to_text(t)[0]
    assert "11월 > 매출: 132" in text and "매장: 강남" in text


def test_messy_retailer_sheet_splits_tables_and_drops_totals():
    from app.ingest.tables import normalize_sheet
    grid = [
        ["Sell-out Report", None, None, None, None],
        ["기간: 11월", None, None, None, "단위: 천원"],
        [None] * 5,
        ["권역", "매장", "제품", "판매금액", "전월비"],
        ["서울", "강남", "부스터", "17,064", "31.7%"],
        ["서울", "강남", "세럼", "16,740", "9.4%"],
        ["서울", "소계", None, "33,804", "19.6%"],
        ["합계", None, None, "33,804", "19.6%"],
        [None] * 5,
        ["카테고리 순위", None, None, None, None],
        ["순위", "브랜드", "판매금액", None, None],
        [1, "A사", "41,200", None, None],
        [None] * 5,
        ["※ 각주", None, None, None, None],
    ]
    t1, t2 = normalize_sheet(grid, "Sell-out", "시트 'Sell-out'")
    assert t1.columns == ["권역", "매장", "제품", "판매금액", "전월비 (%)"]
    assert t1.types == ["VARCHAR", "VARCHAR", "VARCHAR", "DOUBLE", "DOUBLE"]
    assert t1.rows == [["서울", "강남", "부스터", 17064.0, 31.7], ["서울", "강남", "세럼", 16740.0, 9.4]]
    assert "기간: 11월 단위: 천원" in t1.name and "소계·합계 행 2개 제외" in t1.name
    assert t1.locator == "시트 'Sell-out' 표 1"
    assert t2.columns == ["순위", "브랜드", "판매금액"] and t2.rows == [[1.0, "A사", 41200.0]]
    assert "카테고리 순위" in t2.name
