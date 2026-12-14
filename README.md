# marketing-assistant

마케터가 유통 채널·매장에서 받은 자료(엑셀·PPT·워드)를 올리면 팀·브랜드 단위 공유 히스토리에 쌓고,
그 자료를 근거로 **찾기 · 계산된 답 · 보고 자료 생성**을 해 주는 업무 비서 AI. 대상 브랜드는 프라엘.

실제 자료 없이 만들 수 있는 부분의 **MVP**다. 시연 자료(`demo/`)는 전부 가상 데이터다.

## 구조

| 경로 | 역할 |
|---|---|
| `app/ingest/` | 업로드 → 파싱(xlsx·docx·pptx) → 다단 헤더를 `상위 > 하위` 열 이름으로 편 표 + 검색용 청크 |
| `app/ingest/meta.py` | 파일의 기준 기간(YYYY-MM)·채널 태깅. 경량 모델 → 실패 시 파일명 규칙 |
| `app/search/` | 키워드(tsvector) + 벡터(pgvector) 혼합 검색, RRF 융합, 개인본·공유본 중복 제거 |
| `app/calc/` | 모델이 만든 SQL 을 검사 후 질의별 인메모리 DuckDB 에서 실행 |
| `app/charts.py` | SQL 결과 → Vega-Lite 차트 명세(막대·선·원). 값은 계산 결과에서만, 스타일은 고정 템플릿 |
| `app/generate/` | 구조화 명세(JSON) → PPT. 표와 편집 가능한 기본 차트 |
| `app/agent/` | 도구 선택 루프(`search_documents` · `list_tables` · `run_sql` · `create_chart` · `create_pptx` · 선택 시 `web_search`) |
| `app/websearch.py` | 웹 검색(Tavily·Brave). 질문마다 사용자가 켠 경우만, 검색어는 내보내기 전에 검사 |
| `app/llm/` | OpenAI 호환 게이트웨이 클라이언트. 판단·생성은 고급 모델, `LIGHT_PURPOSES` 만 경량 모델 |
| `app/migrate.py` · `db/migrations/` | 스키마 변경 적용기와 변경 파일 |
| `db/schema.sql` | 기준 스키마 + 워크스페이스(팀 × 브랜드)·개인/공유·열람 등급 RLS |
| `web/` | 개발 콘솔 화면(`DEV_AUTH=true` 일 때만 열림). 라이브러리는 `web/vendor/` 에 함께 둔다(외부 연결 없음) |
| `THIRD_PARTY_LICENSES.md` | 사용한 오픈소스와 라이선스 |

## 원칙

1. **권한은 조회 계층에서.** 업무 쿼리는 `db.session()` 만 쓴다(`ma_app` 역할 + RLS). 검색 후 거르지 않는다.
2. **숫자는 계산 결과에서만.** 수치 답변은 `run_sql` 결과만 쓰고, 운영 DB 에는 모델 SQL 이 닿지 않는다.
3. **답에는 근거.** 파일명과 시트·슬라이드 위치, 어느 기간 자료인지를 함께 돌려준다. 없으면 "확인 불가".
4. **기본 닫힘.** 인증 미구성(`DEV_AUTH=false`)이면 모든 업무 API 가 401. 올린 자료의 기본 공개 범위는 "나만 보기".
5. **모델 출력은 검증 후 저장.** 태깅 결과는 형식을 검사하고 파일에 실제로 적힌 값만 받는다.
6. **모델이 쓴 코드는 실행하지 않는다.** 차트는 모델이 종류와 열만 고르고, 명세와 값은 서버가 만든다.

## 실행

```bash
cp .env.example .env                    # DEV_AUTH=true, LLM_BASE_URL·LLM_API_KEY 설정
cp litellm/.env.example litellm/.env    # Bedrock·EXAONE 키
docker compose up -d --build --wait     # Postgres(5434) · LiteLLM(4000) · 앱(9100)
docker compose exec app python scripts/seed_dev.py
open http://localhost:9100
```

코드를 고치며 개발할 때는 `docker compose up -d --wait postgres litellm` 뒤
`uv sync && uv run uvicorn app.main:app --port 9100 --reload`.

테스트: `uv run pytest -q` (DB 없이 돈다)

## 스키마 변경

- `db/schema.sql` 은 기준 스키마로 고정한다. 바꿀 것은 `db/migrations/NNN_이름.sql` 을 새 번호로 추가한다.
- 앱이 기동할 때(그리고 첫 DB 접근 때) 아직 적용하지 않은 파일을 순서대로, 한 트랜잭션으로 적용한다.
  수동 실행은 `uv run python scripts/migrate.py`.
- 이미 적용된 파일은 고치지 않는다. 적용 기록은 `schema_migrations` 표, 현재 버전은 `/health` 의 `schema`.
- 태깅 도입 전에 올린 파일은 `uv run python scripts/backfill_meta.py` 로 기간·채널을 채운다.

## 운영 확인용 질의

```sql
-- 벡터 검색이 실제로 켜져 있는가(임베딩있음 이 0 이면 키워드 검색만 동작 중)
SELECT count(*) AS 전체, count(embedding) AS 임베딩있음 FROM chunks;
-- 태깅을 어느 모델이 했는가(경량 모델 호출 증빙)
SELECT meta_source, count(*) FROM files WHERE kind = 'upload' GROUP BY 1;
-- 질문당 토큰·시간
SELECT created_at, model, llm_calls, prompt_tokens, completion_tokens, duration_ms FROM runs ORDER BY created_at DESC LIMIT 20;
```

## 상태 (2026-12-14)

| 항목 | 상태 |
|---|---|
| 파싱·표 정규화·SQL 검사·계산·차트·PPT 생성·에이전트 루프·웹 검색 검사·태깅·변경 적용기 | 단위 테스트 98건 통과 |
| 업로드·중복·개인/공유·열람 등급·RLS·기간 필터·사용량 기록·차트·PPT 차트·스키마 변경(기존 DB/빈 DB/실패 시 되돌림) | 로컬 Postgres 16 + 가짜 모델로 통합 확인 52항목(pgvector 없이) |
| 화면 차트 렌더링(막대·선·원, 넓은 화면·좁은 화면) | 헤드리스 브라우저로 확인. 외부 요청 0건 |
| 실제 모델로 `/ask` | Opus 5 로 질문 4건 수치 일치 확인. Opus 5.5 는 도구 여러 단계 호출까지 동작 확인(자료 없는 상태). **차트 도구를 실제 모델이 쓰는 것은 미확인** |
| 벡터 검색(pgvector·임베딩) | **미검증** — 위 질의로 확인 필요 |
| 경량 모델(EXAONE) 태깅 | 코드·검증 로직은 테스트됨. **실제 EXAONE 응답 품질은 미확인** |
| 웹 검색 실제 호출 | **미검증**(키 없음) |
| SSO 인증, 업로드 검사(개인정보·업무 외 자료), 엑셀·워드 생성, 회사 보고 템플릿 | 미구현 |
| 지표 정의 사전, 지저분한 실제 시트 대응 | 실제 샘플 확보 후 |

## 알려진 한계

- 기준 기간은 파일당 하나(여러 달을 담은 파일은 가장 최근 달)다. 채널은 파일명·제목에 적힌 경우만 단다.
- 한국어 키워드 검색은 공백 토큰 + 접두 일치다. 형태소 분석은 품질 측정 후 결정.
- 표의 행을 JSONB 로 통째 보관한다. 파일이 커지면 행 테이블로 분리해야 한다.
- 고급 모델을 `global.*` 추론 프로파일로 부른다. 요청이 서울 밖 리전에서 처리될 수 있어 가상 데이터 시연 한정이다.
- 차트는 막대·선·원 세 가지다. 차트는 질문마다 새로 계산하며 저장하지 않는다(이전 답변의 차트를 다음 질문에서 재사용할 수 없다).
- 답변을 한 번에 돌려준다(스트리밍 없음). 긴 질문은 수십 초 동안 화면이 기다린다.
