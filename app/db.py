"""DB 접근. 업무 쿼리는 반드시 `session()` 으로 — RLS 가 적용되는 유일한 경로다."""
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app import migrate
from app.config import settings


@contextmanager
def session(user):
    """ma_app 역할 + 사용자 범위(워크스페이스·본인·열람 등급)를 건 트랜잭션. 범위 밖 행은 조회·삽입 모두 불가."""
    migrate.ensure()            # 스키마가 최신인지 프로세스당 한 번 확인(이후에는 플래그 검사뿐)
    with psycopg.connect(settings.DATABASE_URL, row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute("SET LOCAL ROLE ma_app")
            conn.execute("SELECT set_config('app.workspace_ids', %s, true)",
                         (",".join(str(int(w)) for w in user.workspace_ids),))
            conn.execute("SELECT set_config('app.user_id', %s, true)", (user.id,))
            conn.execute("SELECT set_config('app.user_level', %s, true)", (str(int(user.level)),))
            yield conn


@contextmanager
def admin():
    """RLS 를 거치지 않는 연결. 인증 조회·실행 기록 전용 — 자료 테이블에 쓰지 말 것."""
    migrate.ensure()
    with psycopg.connect(settings.DATABASE_URL, row_factory=dict_row) as conn:
        yield conn
