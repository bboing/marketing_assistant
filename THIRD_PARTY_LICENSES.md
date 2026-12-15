# 서드파티 라이선스

작성 기준 2026-12-14. 과제 산출물의 오픈소스 사용 목록에 그대로 옮길 수 있게 정리한다.
의존성을 올리거나 추가하면 이 문서도 함께 고친다.

## 화면에 포함한 JavaScript 라이브러리 (`web/vendor/`)

| 파일 | 패키지 | 버전 | 라이선스 | 용도 |
|---|---|---|---|---|
| `vega.min.js` | vega | 6.4.2 | BSD-3-Clause | 차트 렌더링 엔진 |
| `vega-lite.min.js` | vega-lite | 6.5.0 | BSD-3-Clause | 차트 명세 |
| `vega-embed.min.js` | vega-embed | 7.5.0 | BSD-3-Clause | 차트를 화면에 붙이는 부품 |
| `marked.min.js` | marked | 12.0.2 | MIT | 답변 마크다운 표시 |
| `purify.min.js` | DOMPurify | 3.1.6 | MPL-2.0 또는 Apache-2.0 (Apache-2.0 로 사용) | 답변 HTML 정화 |

배포 파일을 수정 없이 그대로 둔다. 이 패키지들이 끌어오는 의존성 89개의 목록과 라이선스 전문은
[`web/vendor/THIRD_PARTY_LICENSES.txt`](web/vendor/THIRD_PARTY_LICENSES.txt) 에 있다.
종류별 개수: BSD-3-Clause 38 · ISC 28 · MIT 19 · 0BSD 2 · MPL-2.0/Apache-2.0 1 · Unlicense 1. GPL 계열은 없다.

## Python 패키지 (`uv.lock` 기준 설치본)

| 패키지 | 버전 | 라이선스 | 비고 |
|---|---|---|---|
| annotated-doc | 0.0.7 | MIT |  |
| annotated-types | 0.8.0 | MIT |  |
| anyio | 4.16.0 | MIT |  |
| certifi | 2026.11.20 | MPL-2.0 |  |
| click | 8.5.1 | BSD-3-Clause |  |
| duckdb | 2.0.1 | MIT |  |
| et_xmlfile | 2.0.0 | MIT |  |
| fastapi | 0.168.0 | MIT |  |
| h11 | 0.16.0 | MIT |  |
| httpcore | 1.0.9 | BSD-3-Clause |  |
| httpx | 0.29.0 | BSD-3-Clause |  |
| idna | 3.22 | BSD-3-Clause |  |
| iniconfig | 2.3.1 | MIT | 개발·테스트 전용(배포 이미지에 없음) |
| lxml | 6.2.1 | BSD-3-Clause |  |
| openpyxl | 3.1.5 | MIT |  |
| opentelemetry-api | 1.46.1 | Apache-2.0 |  |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | 개발·테스트 전용(배포 이미지에 없음) |
| pillow | 13.0.0 | MIT-CMU |  |
| pluggy | 1.7.0 | MIT | 개발·테스트 전용(배포 이미지에 없음) |
| psycopg | 3.3.10 | LGPL-3.0-only | **LGPL — 아래 참고** |
| psycopg-binary | 3.3.10 | LGPL-3.0-only | **LGPL — 아래 참고** |
| pydantic | 2.14.4 | MIT |  |
| pydantic-settings | 2.16.4 | MIT |  |
| pydantic_core | 2.50.5 | MIT |  |
| Pygments | 2.21.0 | BSD-2-Clause | 개발·테스트 전용(배포 이미지에 없음) |
| pytest | 9.2.0 | MIT | 개발·테스트 전용(배포 이미지에 없음) |
| python-docx | 1.2.0 | MIT |  |
| python-dotenv | 1.2.4 | BSD-3-Clause |  |
| python-multipart | 0.0.34 | Apache-2.0 |  |
| python-pptx | 1.0.2 | MIT |  |
| starlette | 1.10.0 | BSD-3-Clause |  |
| typing-inspection | 0.4.5 | MIT |  |
| typing_extensions | 4.16.0 | PSF-2.0 |  |
| uvicorn | 0.56.0 | BSD-3-Clause |  |
| xlsxwriter | 3.3.6 | BSD-2-Clause |  |

## 확인이 필요한 항목

- **psycopg (LGPL-3.0-only)**: PostgreSQL 드라이버. 수정하지 않고 라이브러리로 불러 쓰는 형태이며, 우리 소스의 공개를 요구하는 GPL 과는 다르다.
  다만 배포물(예: Docker 이미지)에 포함해 외부에 넘길 때는 LGPL 고지와 라이브러리 교체 가능성 보장 같은 조건이 붙는다.
  납품 형태가 정해지면 회사 오픈소스 정책 담당의 확인을 받는다.
- **certifi (MPL-2.0)**: 인증서 묶음. 수정 없이 사용.
- 위 판단은 각 패키지가 스스로 적어 둔 라이선스 표기를 옮긴 것이며 법률 검토가 아니다.
