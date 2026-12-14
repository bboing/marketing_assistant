"""혼합 검색: 키워드(tsvector) + 벡터(pgvector) → RRF 융합.

권한은 RLS(세션)와 명시적 workspace 조건 두 겹으로 건다 — 검색 '후' 거르지 않는다.
한국어 키워드는 'simple' 설정 + 접두 일치(조사 대응)로 시작한다. 형태소 분석은 품질 측정 후 결정.
"""
import re

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def to_or_tsquery(query: str, max_terms: int = 12) -> str | None:
    toks = []
    for t in _TOKEN_RE.findall(query):
        if t not in toks:
            toks.append(t)
    if not toks:
        return None
    return " | ".join("'" + t.replace("'", "''") + "':*" for t in toks[:max_terms])


def rrf(rankings: list[list], k: int = 60) -> list[tuple]:
    """순위 목록 여러 개 → (id, 점수) 내림차순."""
    score = {}
    for ranking in rankings:
        for rank, _id in enumerate(ranking, 1):
            score[_id] = score.get(_id, 0.0) + 1.0 / (k + rank)
    return sorted(score.items(), key=lambda x: (-x[1], str(x[0])))


def search(conn, workspace_ids: list[int], query: str, embedding=None,
           limit: int = 6, pool: int = 30) -> list[dict]:
    if not workspace_ids:
        return []
    rankings = []
    tsq = to_or_tsquery(query)
    if tsq:
        rows = conn.execute(
            "SELECT id FROM chunks WHERE workspace_id = ANY(%s) AND tsv @@ to_tsquery('simple', %s) "
            "ORDER BY ts_rank(tsv, to_tsquery('simple', %s)) DESC, id LIMIT %s",
            (workspace_ids, tsq, tsq, pool)).fetchall()
        rankings.append([r["id"] for r in rows])
    if embedding is not None:
        vec = "[" + ",".join(f"{x:.6f}" for x in embedding) + "]"
        rows = conn.execute(
            "SELECT id FROM chunks WHERE workspace_id = ANY(%s) AND embedding IS NOT NULL "
            "ORDER BY embedding <=> %s::vector, id LIMIT %s",
            (workspace_ids, vec, pool)).fetchall()
        rankings.append([r["id"] for r in rows])

    top = [i for i, _ in rrf(rankings)[:limit * 3]]    # 중복 제거로 줄어들 몫까지 넉넉히
    if not top:
        return []
    rows = conn.execute(
        "SELECT c.id, c.locator, c.content, c.min_level, c.private_to, f.id AS file_id, f.filename, f.sha256, "
        "       f.period, f.store AS channel "
        "FROM chunks c JOIN files f ON f.id = c.file_id WHERE c.id = ANY(%s)", (top,)).fetchall()
    by_id = {r["id"]: r for r in rows}
    return dedupe([by_id[i] for i in top if i in by_id])[:limit]


def dedupe(rows: list[dict]) -> list[dict]:
    """같은 파일(sha256)의 같은 위치가 개인본·공유본으로 겹치면 하나만 남긴다(팀 공유본 우선, 순서 유지)."""
    best, order = {}, []
    for r in rows:
        key = (r.get("sha256") or r["file_id"], r["locator"])
        if key not in best:
            best[key] = r
            order.append(key)
        elif best[key].get("private_to") is not None and r.get("private_to") is None:
            best[key] = r
    return [best[k] for k in order]
