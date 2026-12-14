-- 파일 기준 기간·채널의 출처 기록 + 질의별 모델 사용량.
-- files.period(YYYY-MM) · files.store(채널·매장) 열은 기준 스키마에 이미 있고, 이번부터 업로드 때 채운다.
ALTER TABLE files ADD COLUMN IF NOT EXISTS meta_source TEXT;      -- model:<모델명> | filename | none
CREATE INDEX IF NOT EXISTS idx_files_period ON files (workspace_id, period);

ALTER TABLE runs ADD COLUMN IF NOT EXISTS llm_calls         INT;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS prompt_tokens     INT;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS completion_tokens INT;  -- 사고(thinking) 토큰 포함
ALTER TABLE runs ADD COLUMN IF NOT EXISTS duration_ms       INT;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS model             TEXT; -- 실제로 응답한 모델
