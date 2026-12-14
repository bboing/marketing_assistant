"""스키마 변경을 수동으로 적용한다(앱은 기동 시 자동으로 적용한다).

    uv run python scripts/migrate.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import migrate  # noqa: E402

applied = migrate.apply()
print("적용:", ", ".join(applied) if applied else "없음(최신)")
print("현재:", migrate.current())
