"""개발용 시드: 워크스페이스 2개와 사용자 2명. 권한 분리 시연(다른 브랜드 자료가 안 보이는지)에 쓴다.

    uv run python scripts/seed_dev.py
"""
import os
import sys

import psycopg

# scripts/ 에서 직접 실행해도 프로젝트 루트의 app 패키지를 찾도록 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import settings  # noqa: E402

WORKSPACES = [("마케팅1팀", "프라엘"), ("마케팅2팀", "타브랜드")]
USERS = {"user_a": "프라엘", "user_b": "프라엘", "user_c": "타브랜드"}
# 직급 체계는 미정 — 구조 확인용 임시값. 확정되면 이 매핑만 바꾼다.
ROLE_LEVELS = {"사원": 0, "팀장": 1, "임원": 2}
TITLES = {"user_a": "사원", "user_b": "팀장", "user_c": "사원"}

with psycopg.connect(settings.DATABASE_URL) as conn:
    ids = {}
    for team, brand in WORKSPACES:
        row = conn.execute(
            "INSERT INTO workspaces (team, brand) VALUES (%s, %s) "
            "ON CONFLICT (team, brand) DO UPDATE SET team = EXCLUDED.team RETURNING id",
            (team, brand)).fetchone()
        ids[brand] = row[0]
    for title, level in ROLE_LEVELS.items():
        conn.execute("INSERT INTO role_levels (title, level) VALUES (%s, %s) "
                     "ON CONFLICT (title) DO UPDATE SET level = EXCLUDED.level", (title, level))
    for user, title in TITLES.items():
        conn.execute("INSERT INTO users (user_id, title) VALUES (%s, %s) "
                     "ON CONFLICT (user_id) DO UPDATE SET title = EXCLUDED.title", (user, title))
    for user, brand in USERS.items():
        conn.execute("INSERT INTO user_workspaces (user_id, workspace_id) VALUES (%s, %s) "
                     "ON CONFLICT DO NOTHING", (user, ids[brand]))
    print("seeded:", ids)
