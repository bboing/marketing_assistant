"""수치 계산 실행기.

질의마다 빈 인메모리 DuckDB 를 만들고, 사용자가 볼 수 있는 표만 `t<id>` 로 실어 SQL 을 돌린다.
운영 DB 에는 모델이 만든 SQL 이 닿지 않고, 외부 파일·네트워크 접근도 잠근다.
"""
import duckdb

from app.calc import sql_guard

MAX_RESULT_ROWS = 200


def _q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def run_sql(sql: str, tables: dict[int, dict]) -> dict:
    """tables: {id: {"columns": [{"name","type"}], "rows": [[...]]}}"""
    stmt = sql_guard.check(sql)
    missing = [i for i in sql_guard.referenced_tables(stmt) if i not in tables]
    if missing:
        raise sql_guard.UnsafeSQL(f"접근할 수 없는 표: {', '.join(f't{i}' for i in missing)}")

    con = duckdb.connect(":memory:")
    try:
        for tid, t in tables.items():
            cols = ", ".join(f"{_q(c['name'])} {'DOUBLE' if c['type'] == 'DOUBLE' else 'VARCHAR'}"
                             for c in t["columns"])
            con.execute(f"CREATE TABLE t{int(tid)} ({cols})")
            if t["rows"]:
                marks = ", ".join("?" for _ in t["columns"])
                con.executemany(f"INSERT INTO t{int(tid)} VALUES ({marks})", t["rows"])
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        cur = con.execute(stmt)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_RESULT_ROWS + 1)
    finally:
        con.close()
    return {"columns": columns,
            "rows": [list(r) for r in rows[:MAX_RESULT_ROWS]],
            "truncated": len(rows) > MAX_RESULT_ROWS}
