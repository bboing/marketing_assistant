"""업로드 1건 처리: 원본 보관 → 파싱 → 청크·표 적재. 같은 워크스페이스의 동일 파일은 재적재하지 않는다."""
import hashlib
import json
import os

from app import storage
from app.ingest import meta, parsers
from app.ingest.tables import table_to_text

EMBED_BATCH = 32


def ingest(conn, *, workspace_id: int, uploader: str, filename: str, data: bytes, llm,
           private: bool = True, min_level: int = 0) -> dict:
    """private=True 면 올린 사람만 보는 개인 자료, False 면 팀·브랜드 공유 자료."""
    owner = uploader if private else None
    sha = hashlib.sha256(data).hexdigest()
    dup = conn.execute(
        "SELECT id FROM files WHERE workspace_id = %s AND sha256 = %s AND kind = 'upload' "
        "AND private_to IS NOT DISTINCT FROM %s",
        (workspace_id, sha, owner)).fetchone()
    if dup:
        return {"file_id": str(dup["id"]), "duplicate": True}

    doc = parsers.parse(filename, data)                    # 실패 시 아무것도 저장하지 않는다
    blocks = parsers.chunk_blocks(doc.blocks) if doc.merge_blocks else doc.blocks
    chunks = [(b.locator, b.text) for b in blocks]
    table_chunks = [(t, [(t.locator, text) for text in table_to_text(t)]) for t in doc.tables]

    # 기준 기간·채널 — 경량 모델 우선, 실패하면 파일명 규칙. 업로드를 막지 않는다.
    head = "\n".join([c[1] for c in chunks] + [tc[0][1] for _, tc in table_chunks if tc])
    tags = meta.extract(filename, head, llm)

    blob = storage.save(data, os.path.splitext(filename)[1].lower())
    file_id = conn.execute(
        "INSERT INTO files (workspace_id, uploader, filename, sha256, blob_path, private_to, min_level, "
        "                   period, store, meta_source) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (workspace_id, uploader, filename, sha, blob, owner, min_level,
         tags["period"], tags["channel"], tags["source"])).fetchone()["id"]

    for t, tc in table_chunks:
        chunks += tc
        conn.execute(
            "INSERT INTO data_tables (file_id, workspace_id, private_to, min_level, name, locator, columns, rows) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (file_id, workspace_id, owner, min_level, t.name, t.locator,
             json.dumps([{"name": c, "type": ty} for c, ty in zip(t.columns, t.types)],
                        ensure_ascii=False),
             json.dumps(t.rows, ensure_ascii=False)))

    embedded = 0
    for i in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[i:i + EMBED_BATCH]
        vecs = llm.embed([c[1] for c in batch]) or [None] * len(batch)
        embedded += sum(v is not None for v in vecs)
        for (locator, text), vec in zip(batch, vecs):
            conn.execute(
                "INSERT INTO chunks (file_id, workspace_id, private_to, min_level, locator, content, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                (file_id, workspace_id, owner, min_level, locator, text, _vec(vec)))

    return {"file_id": str(file_id), "duplicate": False, "visibility": "private" if private else "team", "min_level": min_level,
            "chunks": len(chunks), "tables": len(doc.tables),
            # embedded 가 0 이면 이 파일은 키워드 검색으로만 찾힌다(임베딩 미설정·장애)
            "embedded": embedded,
            "period": tags["period"], "channel": tags["channel"], "meta_source": tags["source"]}


def _vec(v):
    return None if v is None else "[" + ",".join(f"{x:.6f}" for x in v) + "]"
