import pytest

from app.calc import engine, sql_guard

T = {7: {"columns": [{"name": "매장", "type": "VARCHAR"}, {"name": "10월 > 매출", "type": "DOUBLE"},
                     {"name": "11월 > 매출", "type": "DOUBLE"}],
         "rows": [["강남", 100.0, 132.0], ["홍대", 50.0, 40.0]]}}


def test_growth_rate():
    r = engine.run_sql(
        'SELECT "매장", round(("11월 > 매출" - "10월 > 매출") / "10월 > 매출" * 100, 1) AS 증감률 '
        'FROM t7 ORDER BY "매장"', T)
    assert r["columns"] == ["매장", "증감률"]
    assert r["rows"] == [["강남", 32.0], ["홍대", -20.0]]


def test_table_outside_scope_is_rejected():
    with pytest.raises(sql_guard.UnsafeSQL, match="접근할 수 없는 표: t9"):
        engine.run_sql("SELECT * FROM t9", T)


@pytest.mark.parametrize("sql", [
    "DROP TABLE t7",
    "SELECT 1; SELECT 2",
    "COPY t7 TO '/tmp/x.csv'",
    "WITH x AS (SELECT 1) INSERT INTO t7 SELECT * FROM x",
    "",
])
def test_guard_blocks(sql):
    with pytest.raises(sql_guard.UnsafeSQL):
        sql_guard.check(sql)


def test_guard_ignores_keywords_inside_literals():
    assert sql_guard.check('SELECT "set", \'drop\' FROM t7;') == 'SELECT "set", \'drop\' FROM t7'


def test_external_file_access_is_locked():
    with pytest.raises(Exception):
        engine.run_sql("SELECT * FROM read_csv('/etc/passwd'), t7", T)


def test_referenced_tables():
    assert sql_guard.referenced_tables("SELECT * FROM t12 JOIN t3 USING (a)") == [3, 12]
