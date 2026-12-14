"""API. 핸들러는 동기 함수(def) — FastAPI 가 스레드풀에서 돌리므로 LLM·DB 대기가 이벤트 루프를 막지 않는다."""
import json
import logging
import os
from contextlib import asynccontextmanager
from urllib.parse import quote

import psycopg

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db, migrate, storage, websearch
from app.agent import loop
from app.agent.tools import Toolbox
from app.auth import User, current_user
from app.config import settings
from app.ingest import parsers, pipeline
from app.llm.client import LLM, LLMError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def _lifespan(_app):
    """기동 시 스키마 변경을 적용한다. DB 가 아직 없으면 넘어가고, 첫 DB 접근 때 다시 시도한다."""
    try:
        migrate.ensure()
    except Exception as e:
        logging.getLogger("ma").error("기동 시 스키마 확인 실패(%s) — 첫 요청에서 다시 시도", type(e).__name__)
    yield


app = FastAPI(title="marketing-assistant", version="0.0.1", lifespan=_lifespan)
llm = LLM()


@app.exception_handler(psycopg.OperationalError)
def _db_down(_request, _exc):
    """DB 연결 실패는 500 이 아니라 503 — 호출 측이 '일시 장애'로 구분할 수 있게."""
    logging.getLogger("ma").error("DB 연결 실패")
    return JSONResponse(status_code=503, content={"detail": "db unavailable"})


_WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
_WEB = os.path.join(_WEB_DIR, "index.html")
# 화면이 쓰는 라이브러리는 저장소에 함께 둔다 — 외부 CDN 이 막힌 망에서도 동작해야 한다.
app.mount("/static", StaticFiles(directory=_WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def web():
    """개발 콘솔. 사용자 전환이 들어 있어 DEV_AUTH 환경에서만 연다."""
    if not settings.DEV_AUTH:
        raise HTTPException(404, "Not Found")
    return FileResponse(_WEB)


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    web: bool = False                 # 이 질문에서 웹 검색을 쓸지(사용자가 켠 경우만)


@app.get("/health")
def health():
    try:
        with db.admin() as conn:
            conn.execute("SELECT 1")
            schema = conn.execute("SELECT max(name) AS v FROM schema_migrations").fetchone()["v"]
            # 임베딩이 '설정됨'과 '실제로 저장됨'은 다르다 — 저장 건수를 같이 본다(개발 환경에서만 노출)
            stats = conn.execute("SELECT count(*) AS chunks, count(embedding) AS embedded FROM chunks").fetchone() \
                if settings.DEV_AUTH else None
    except Exception:
        raise HTTPException(503, "db unavailable")
    out = {"status": "ok", "llm": bool(settings.LLM_BASE_URL), "embed": bool(settings.EMBED_BASE_URL),
           "schema": schema}
    if stats:
        out["chunks"], out["embedded_chunks"] = stats["chunks"], stats["embedded"]
    return out


@app.get("/me")
def me(user: User = Depends(current_user)):
    """내 직급·열람 등급과, 올릴 때 걸 수 있는 열람 제한 선택지(내 등급 이하)."""
    with db.admin() as conn:
        rows = conn.execute("SELECT level, string_agg(title, '·' ORDER BY title) AS titles FROM role_levels "
                            "WHERE level <= %s GROUP BY level ORDER BY level", (user.level,)).fetchall()
    return {"id": user.id, "title": user.title, "level": user.level, "web_search": websearch.available(),
            "levels": [{"level": r["level"], "titles": r["titles"]} for r in rows]}


@app.get("/workspaces")
def workspaces(user: User = Depends(current_user)):
    with db.session(user) as conn:
        return conn.execute("SELECT id, team, brand FROM workspaces WHERE id = ANY(%s) ORDER BY id",
                            (user.workspace_ids,)).fetchall()


@app.post("/files")
def upload(workspace_id: int = Form(...), file: UploadFile = File(...),
           visibility: str = Form("private"), min_level: int = Form(0),
           user: User = Depends(current_user)):
    """visibility: private(나만 보기, 기본) | team(팀·브랜드 공유). 기본을 좁은 쪽으로 둔다."""
    if visibility not in ("private", "team"):
        raise HTTPException(422, "visibility 는 private 또는 team 이어야 합니다.")
    if not 0 <= min_level <= user.level:
        raise HTTPException(403, "본인 등급보다 높은 열람 제한은 걸 수 없습니다.")
    if workspace_id not in user.workspace_ids:
        raise HTTPException(403, "해당 팀·브랜드에 올릴 권한이 없습니다.")
    data = file.file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "파일이 너무 큽니다.")
    filename = os.path.basename(file.filename or "upload")
    try:
        with db.session(user) as conn:
            return pipeline.ingest(conn, workspace_id=workspace_id, uploader=user.id,
                                   filename=filename, data=data, llm=llm,
                                   private=(visibility == "private"), min_level=min_level)
    except parsers.UnsupportedFile as e:
        raise HTTPException(415, str(e))


@app.get("/files")
def list_files(user: User = Depends(current_user)):
    with db.session(user) as conn:
        return conn.execute(
            # 같은 파일이 개인본·공유본으로 둘 다 있으면 하나만(팀 공유본 우선)
            "SELECT * FROM (SELECT DISTINCT ON (CASE WHEN kind = 'upload' THEN sha256 ELSE id::text END) "
            "       id, workspace_id, uploader, filename, kind, created_at, min_level, period, store AS channel, "
            "       (private_to IS NOT NULL) AS private FROM files "
            "       ORDER BY CASE WHEN kind = 'upload' THEN sha256 ELSE id::text END, "
            "                (private_to IS NOT NULL), created_at) f "
            "ORDER BY created_at DESC LIMIT 200").fetchall()


@app.post("/files/{file_id}/share")
def share(file_id: str, user: User = Depends(current_user)):
    """내 개인 자료를 팀·브랜드 공유로 전환한다. 되돌리기는 아직 없다."""
    try:
        with db.session(user) as conn:
            row = conn.execute(
                "UPDATE files SET private_to = NULL WHERE id = %s::uuid AND kind = 'upload' "
                "AND uploader = %s AND private_to = %s RETURNING id", (file_id, user.id, user.id)).fetchone()
            if not row:
                raise HTTPException(404, "공유로 바꿀 수 있는 내 개인 자료가 아닙니다.")
            conn.execute("UPDATE chunks SET private_to = NULL WHERE file_id = %s::uuid", (file_id,))
            conn.execute("UPDATE data_tables SET private_to = NULL WHERE file_id = %s::uuid", (file_id,))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "같은 파일이 이미 팀에 공유되어 있습니다.")
    except psycopg.errors.InvalidTextRepresentation:
        raise HTTPException(404, "파일을 찾을 수 없습니다.")
    return {"file_id": file_id, "visibility": "team"}


@app.get("/files/{file_id}/download")
def download(file_id: str, user: User = Depends(current_user)):
    with db.session(user) as conn:
        try:
            row = conn.execute("SELECT filename, blob_path FROM files WHERE id = %s::uuid",
                               (file_id,)).fetchone()
        except Exception:
            row = None
    if not row:                                   # 권한 없음과 없음을 구분하지 않는다
        raise HTTPException(404, "파일을 찾을 수 없습니다.")
    return Response(storage.load(row["blob_path"]), media_type="application/octet-stream",
                    headers={"Content-Disposition":
                             f"attachment; filename*=UTF-8''{quote(row['filename'])}"})


@app.post("/ask")
def ask(body: AskBody, user: User = Depends(current_user)):
    toolbox = Toolbox(user, llm)
    try:
        result = loop.run(body.question, toolbox, llm, settings.AGENT_MAX_STEPS,
                          web=body.web and websearch.available())
    except LLMError as e:
        raise HTTPException(502, str(e))
    u = result.get("usage") or {}
    with db.admin() as conn:
        conn.execute("INSERT INTO runs (user_id, user_level, accessed, question, steps, answer, "
                     "                  llm_calls, prompt_tokens, completion_tokens, duration_ms, model) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (user.id, user.level, json.dumps(result["sources"], ensure_ascii=False), body.question,
                      json.dumps(result["steps"], ensure_ascii=False, default=str), result["answer"],
                      u.get("llm_calls"), u.get("prompt_tokens"), u.get("completion_tokens"),
                      u.get("duration_ms"), u.get("model")))
    return result
