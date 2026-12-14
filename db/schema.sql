-- 마케터 자료 비서 — 스키마 v0
-- 권한 원칙: 자료는 워크스페이스(팀 × 브랜드) 단위. 앱은 매 트랜잭션 `SET LOCAL ROLE ma_app` 후
-- app.workspace_ids / app.user_id 를 설정하고, 아래 RLS 가 조회 계층에서 걸러 낸다.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE workspaces (
    id     SERIAL PRIMARY KEY,
    team   TEXT NOT NULL,
    brand  TEXT NOT NULL,
    UNIQUE (team, brand)
);

CREATE TABLE user_workspaces (
    user_id      TEXT NOT NULL,
    workspace_id INT  NOT NULL REFERENCES workspaces(id),
    PRIMARY KEY (user_id, workspace_id)
);

-- 직급 → 열람 등급. 실제 직급 체계는 LG 사내 인증(SSO)에서 온다 — 여기서는 '직급명 → 숫자 등급' 매핑만 관리한다.
-- 등급이 높을수록 더 많이 본다. 체계가 확정되면 이 표의 행만 바꾸면 된다(코드·정책 불변).
CREATE TABLE role_levels (
    title TEXT PRIMARY KEY,
    level INT  NOT NULL CHECK (level >= 0)
);

-- 개발용 사용자 표. SSO 연동 후에는 로그인 정보(사번·직급)가 이 자리를 대신한다.
CREATE TABLE users (
    user_id TEXT PRIMARY KEY,
    title   TEXT REFERENCES role_levels(title)
);

CREATE TABLE files (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id INT  NOT NULL REFERENCES workspaces(id),
    uploader     TEXT NOT NULL,
    filename     TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    blob_path    TEXT NOT NULL,
    kind         TEXT NOT NULL DEFAULT 'upload' CHECK (kind IN ('upload', 'generated')),
    private_to   TEXT,                      -- NULL=팀 공유, 값=그 사용자만(개인 자료·생성 자료)
    min_level    INT  NOT NULL DEFAULT 0,   -- 이 등급 이상만 열람(0=제한 없음)
    period       TEXT,                      -- 자료 기준 기간(YYYY-MM). 샘플 확보 후 자동 추출
    store        TEXT,                      -- 채널·매장. 샘플 확보 후 자동 추출
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- 같은 파일이라도 '팀 공유 1건' 과 '사람별 개인 1건' 은 따로 둘 수 있다
CREATE UNIQUE INDEX uq_files_upload ON files (workspace_id, sha256, COALESCE(private_to, '')) WHERE kind = 'upload';

CREATE TABLE chunks (
    id           BIGSERIAL PRIMARY KEY,
    file_id      UUID NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    workspace_id INT  NOT NULL REFERENCES workspaces(id),
    private_to   TEXT,                      -- files.private_to 사본(검색 경로에서 조인 없이 거르기 위해)
    min_level    INT  NOT NULL DEFAULT 0,   -- files.min_level 사본
    locator      TEXT NOT NULL,             -- 시트·슬라이드·문단 위치(근거 표시용)
    content      TEXT NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    embedding    vector(1024)
);
CREATE INDEX idx_chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX idx_chunks_emb ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_ws  ON chunks (workspace_id);

-- 정규화된 표. MVP 는 행을 JSONB 배열로 통째 보관(월 단위 파일 크기 전제). 커지면 행 테이블로 분리.
CREATE TABLE data_tables (
    id           SERIAL PRIMARY KEY,
    file_id      UUID NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    workspace_id INT  NOT NULL REFERENCES workspaces(id),
    private_to   TEXT,                      -- files.private_to 사본
    min_level    INT  NOT NULL DEFAULT 0,   -- files.min_level 사본
    name         TEXT NOT NULL,
    locator      TEXT NOT NULL,
    columns      JSONB NOT NULL,            -- [{"name": "...", "type": "DOUBLE|VARCHAR"}]
    rows         JSONB NOT NULL
);
CREATE INDEX idx_tables_ws ON data_tables (workspace_id);

-- 질의 1건의 실행 기록(누가·무엇을·어떤 도구로). 감사와 품질 추적용.
CREATE TABLE runs (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    TEXT NOT NULL,
    user_level INT  NOT NULL DEFAULT 0,   -- 질의 시점의 열람 등급
    accessed   JSONB NOT NULL DEFAULT '[]', -- 답변에 쓰인 자료(파일·위치·등급) — 열람 감사용
    question   TEXT NOT NULL,
    steps      JSONB NOT NULL,
    answer     TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── 앱 역할 + RLS ─────────────────────────────────────────────────────
CREATE ROLE ma_app NOLOGIN;
GRANT SELECT, INSERT ON files, chunks, data_tables TO ma_app;
GRANT UPDATE (private_to) ON files, chunks, data_tables TO ma_app;   -- 개인 → 팀 공유 전환용
GRANT SELECT ON workspaces TO ma_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ma_app;

ALTER TABLE files       ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks      ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_tables ENABLE ROW LEVEL SECURITY;

CREATE FUNCTION app_workspace_ids() RETURNS int[] LANGUAGE sql STABLE AS $$
    SELECT string_to_array(nullif(current_setting('app.workspace_ids', true), ''), ',')::int[]
$$;

-- 볼 수 있는 행 = (내 워크스페이스) AND (팀 공유이거나 내 개인 자료) AND (내 등급 이상을 요구하지 않음).
-- 세 테이블에 같은 규칙. WITH CHECK 에도 쓰므로 자기 등급보다 높은 제한을 건 행은 넣을 수도 없다.
CREATE FUNCTION app_visible(ws int, owner text, lvl int) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT ws = ANY (app_workspace_ids())
           AND (owner IS NULL OR owner = current_setting('app.user_id', true))
           AND lvl <= COALESCE(nullif(current_setting('app.user_level', true), '')::int, 0)
$$;

CREATE POLICY files_rw ON files TO ma_app
    USING (app_visible(workspace_id, private_to, min_level)) WITH CHECK (app_visible(workspace_id, private_to, min_level));
CREATE POLICY chunks_rw ON chunks TO ma_app
    USING (app_visible(workspace_id, private_to, min_level)) WITH CHECK (app_visible(workspace_id, private_to, min_level));
CREATE POLICY tables_rw ON data_tables TO ma_app
    USING (app_visible(workspace_id, private_to, min_level)) WITH CHECK (app_visible(workspace_id, private_to, min_level));
