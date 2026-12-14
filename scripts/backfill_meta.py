"""기준 기간·채널이 비어 있는 기존 업로드 파일을 다시 태깅한다(태깅 도입 전에 올린 자료용).

    uv run python scripts/backfill_meta.py            # 경량 모델 + 파일명 규칙
    uv run python scripts/backfill_meta.py --no-model  # 파일명 규칙만

관리 작업이라 RLS 를 거치지 않는 연결로 files 의 세 열(period·store·meta_source)만 고친다.
이미 값이 있는 파일(meta_source 가 채워진 파일)은 건드리지 않는다.
"""
import os
import sys

import psycopg
from psycopg.rows import dict_row

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import migrate, storage  # noqa: E402
from app.config import settings  # noqa: E402
from app.ingest import meta, parsers  # noqa: E402
from app.ingest.tables import table_to_text  # noqa: E402
from app.llm.client import LLM  # noqa: E402


class _NoModel:
    def chat(self, *a, **k):
        raise RuntimeError("--no-model")


def main(use_model: bool = True, url: str | None = None, llm=None) -> dict:
    migrate.apply(url)
    llm = llm or (LLM() if use_model else _NoModel())
    counts = {"model": 0, "filename": 0, "none": 0, "skipped": 0}
    with psycopg.connect(url or settings.DATABASE_URL, row_factory=dict_row) as conn:
        rows = conn.execute("SELECT id, filename, blob_path FROM files "
                            "WHERE kind = 'upload' AND meta_source IS NULL ORDER BY created_at").fetchall()
        for r in rows:
            try:
                doc = parsers.parse(r["filename"], storage.load(r["blob_path"]))
            except Exception as e:                       # 원본이 없거나 못 읽으면 건너뛴다
                print(f"건너뜀 {r['filename']}: {type(e).__name__}")
                counts["skipped"] += 1
                continue
            head = "\n".join([b.text for b in doc.blocks] +
                             [t for tb in doc.tables for t in table_to_text(tb)[:1]])
            tags = meta.extract(r["filename"], head, llm)
            conn.execute("UPDATE files SET period = %s, store = %s, meta_source = %s WHERE id = %s",
                         (tags["period"], tags["channel"], tags["source"], r["id"]))
            counts[tags["source"].split(":")[0]] += 1
            print(f"{r['filename']}: {tags['period'] or '-'} / {tags['channel'] or '-'} ({tags['source']})")
    return counts


if __name__ == "__main__":
    print(main(use_model="--no-model" not in sys.argv))
