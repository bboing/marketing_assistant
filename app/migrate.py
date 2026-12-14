"""스키마 변경 적용기.

- 기준 스키마는 `db/schema.sql` (고정). 그 뒤의 변경은 `db/migrations/NNN_이름.sql` 로만 쌓는다.
- 적용 기록은 `schema_migrations` 표. 이미 적용한 파일은 다시 돌리지 않는다.
- 여러 프로세스가 동시에 떠도 한 번만 돌도록 advisory lock 을 잡고, 전부 한 트랜잭션으로 묶는다
  (중간에 실패하면 아무것도 반영되지 않는다).
- 이미 적용된 파일은 고치지 않는다. 바꿀 것이 있으면 새 번호로 추가한다.
"""
import logging
import os
import threading

import psycopg

from app.config import settings

log = logging.getLogger("ma.migrate")

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(_ROOT, "db", "schema.sql")
MIGRATIONS_DIR = os.path.join(_ROOT, "db", "migrations")
BASELINE_NAME = "000_baseline"
_LOCK_KEY = 727001

_lock = threading.Lock()
_done = False


def pending_files(directory: str = MIGRATIONS_DIR) -> list[tuple[str, str]]:
    """[(이름, 경로)] — 파일명 순. 이름은 확장자를 뗀 파일명."""
    if not os.path.isdir(directory):
        return []
    names = sorted(f for f in os.listdir(directory) if f.endswith(".sql"))
    return [(os.path.splitext(f)[0], os.path.join(directory, f)) for f in names]


def apply(url: str | None = None, directory: str = MIGRATIONS_DIR, baseline: str = BASELINE) -> list[str]:
    """아직 적용하지 않은 변경을 순서대로 적용하고, 이번에 적용한 이름 목록을 돌려준다."""
    applied_now = []
    with psycopg.connect(url or settings.DATABASE_URL) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                     "name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations").fetchall()}
        if BASELINE_NAME not in done:
            has_schema = conn.execute("SELECT to_regclass('public.files')").fetchone()[0] is not None
            if not has_schema:                    # 빈 DB — 기준 스키마부터
                with open(baseline, encoding="utf-8") as f:
                    conn.execute(f.read())
                applied_now.append(BASELINE_NAME)
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (BASELINE_NAME,))
        for name, path in pending_files(directory):
            if name in done:
                continue
            with open(path, encoding="utf-8") as f:
                conn.execute(f.read())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (name,))
            applied_now.append(name)
    if applied_now:
        log.info("스키마 변경 적용: %s", ", ".join(applied_now))
    return applied_now


def ensure() -> None:
    """프로세스당 한 번 성공할 때까지 적용을 시도한다. DB 가 내려가 있으면 예외를 그대로 올린다."""
    global _done
    if _done:
        return
    with _lock:
        if not _done:
            apply()
            _done = True


def current(url: str | None = None) -> str | None:
    """마지막으로 적용된 변경 이름(표가 없으면 None)."""
    with psycopg.connect(url or settings.DATABASE_URL) as conn:
        if conn.execute("SELECT to_regclass('public.schema_migrations')").fetchone()[0] is None:
            return None
        row = conn.execute("SELECT max(name) FROM schema_migrations").fetchone()
        return row[0]
