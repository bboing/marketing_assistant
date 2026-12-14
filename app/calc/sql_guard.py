"""모델이 만든 SQL 검사. 조회 1문장만 허용한다(실행기 쪽 격리와 함께 쓰는 1차 방어선)."""
import re

_BLOCKED = re.compile(
    r"\b(attach|detach|copy|install|load|pragma|create|insert|update|delete|drop|alter|"
    r"export|import|set|reset|call|checkpoint|vacuum|use)\b", re.IGNORECASE)
_TABLE_REF = re.compile(r"\bt(\d+)\b")


class UnsafeSQL(ValueError):
    pass


def check(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise UnsafeSQL("빈 쿼리")
    if ";" in s:
        raise UnsafeSQL("한 문장만 허용")
    if not re.match(r"^(select|with)\b", s, re.IGNORECASE):
        raise UnsafeSQL("SELECT/WITH 조회만 허용")
    bare = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", "", s)   # 문자열·식별자 리터럴 제외 후 검사
    m = _BLOCKED.search(bare)
    if m:
        raise UnsafeSQL(f"허용되지 않는 키워드: {m.group(1)}")
    return s


def referenced_tables(sql: str) -> list[int]:
    return sorted({int(x) for x in _TABLE_REF.findall(sql)})
