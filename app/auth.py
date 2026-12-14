"""사용자 식별. MVP 는 개발용 헤더 인증만 있고 기본은 닫혀 있다.

SSO 연동 지점: `current_user` 만 바꾸면 된다 — 로그인 정보의 사번·직급을 받아
`User(id, workspace_ids, title, level)` 을 만들고, 등급은 role_levels 매핑으로 정한다.
매핑에 없는 직급은 등급 0(가장 좁은 범위)으로 떨어진다.
"""
from dataclasses import dataclass

from fastapi import Header, HTTPException

from app import db
from app.config import settings


@dataclass
class User:
    id: str
    workspace_ids: list[int]
    title: str | None = None
    level: int = 0


def current_user(x_user_id: str | None = Header(None)) -> User:
    if not settings.DEV_AUTH:
        raise HTTPException(401, "인증이 구성되지 않았습니다(SSO 미연동). 개발 환경은 DEV_AUTH=true.")
    if not x_user_id:
        raise HTTPException(401, "X-User-Id 헤더가 필요합니다.")
    with db.admin() as conn:
        rows = conn.execute("SELECT workspace_id FROM user_workspaces WHERE user_id = %s",
                            (x_user_id,)).fetchall()
        who = conn.execute(
            "SELECT u.title, COALESCE(r.level, 0) AS level FROM users u "
            "LEFT JOIN role_levels r ON r.title = u.title WHERE u.user_id = %s", (x_user_id,)).fetchone()
    return User(id=x_user_id, workspace_ids=[r["workspace_id"] for r in rows],
                title=who["title"] if who else None, level=who["level"] if who else 0)
