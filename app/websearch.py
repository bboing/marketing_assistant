"""웹 검색 도구. 검색어가 회사 밖(검색 업체)으로 나가는 유일한 경로이므로, 보내기 전에 검사한다.

원칙:
- 질문마다 사용자가 켠 경우에만 모델에 이 도구를 준다(기본 꺼짐).
- 검색어는 짧은 공개 키워드만. 사내 자료의 수치·문구·파일명이 섞이면 보내지 않는다.
- 보낸 검색어와 받은 출처는 전부 응답과 실행 기록에 남긴다.
"""
import re

import httpx

from app.config import settings

MAX_QUERY_CHARS = 80
MAX_QUERY_TERMS = 12
LEAK_WINDOW = 12          # 사내 자료와 이만큼 연속으로 겹치면 '그대로 옮긴 문구'로 본다
_NUM_RE = re.compile(r"\d[\d,]*\.?\d*")
_FILE_RE = re.compile(r"\.(xlsx|xls|pptx|ppt|docx|doc|pdf|csv|hwp)\b", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


class BlockedQuery(ValueError):
    pass


def available() -> bool:
    return settings.WEB_SEARCH_PROVIDER.lower() in ("tavily", "brave") and bool(settings.WEB_SEARCH_API_KEY)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def check_query(query: str, internal_text: str = "") -> str:
    """보내도 되는 검색어면 정리된 문자열을, 아니면 BlockedQuery 를 던진다."""
    q = re.sub(r"\s+", " ", query or "").strip()
    if not q:
        raise BlockedQuery("검색어가 비어 있습니다.")
    if len(q) > MAX_QUERY_CHARS or len(q.split(" ")) > MAX_QUERY_TERMS:
        raise BlockedQuery(f"검색어는 {MAX_QUERY_CHARS}자·{MAX_QUERY_TERMS}단어 이내의 짧은 키워드여야 합니다.")
    if _FILE_RE.search(q):
        raise BlockedQuery("파일명은 검색어에 넣을 수 없습니다.")
    for m in _NUM_RE.findall(q):
        digits = m.replace(",", "").split(".")[0]
        is_year = len(digits) == 4 and 1900 <= int(digits) <= 2099
        if ("," in m or "." in m.rstrip(".") or len(digits) >= 4) and not is_year:
            raise BlockedQuery("구체적인 수치는 검색어에 넣을 수 없습니다(사내 실적이 밖으로 나갈 수 있습니다).")
    if internal_text:
        nq, hay = _norm(q), _norm(internal_text)
        for i in range(0, max(0, len(nq) - LEAK_WINDOW) + 1):
            if len(nq) >= LEAK_WINDOW and nq[i:i + LEAK_WINDOW] in hay:
                raise BlockedQuery("사내 자료의 문구를 그대로 검색어로 쓸 수 없습니다. 일반적인 키워드로 바꾸세요.")
    return q


def search(query: str) -> list[dict]:
    """검사를 통과한 검색어만 넘길 것. 결과: [{title, url, snippet}] (http/https 주소만)."""
    provider, key, n = settings.WEB_SEARCH_PROVIDER.lower(), settings.WEB_SEARCH_API_KEY, settings.WEB_SEARCH_MAX_RESULTS
    if provider == "tavily":
        r = httpx.post("https://api.tavily.com/search", json={"query": query, "max_results": n},
                       headers={"Authorization": f"Bearer {key}"}, timeout=15)
        r.raise_for_status()
        raw = [(x.get("title"), x.get("url"), x.get("content")) for x in r.json().get("results", [])]
    elif provider == "brave":
        r = httpx.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": n},
                      headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=15)
        r.raise_for_status()
        raw = [(x.get("title"), x.get("url"), x.get("description"))
               for x in (r.json().get("web") or {}).get("results", [])]
    else:
        raise RuntimeError("웹 검색이 구성되지 않았습니다.")
    out = []
    for title, url, snippet in raw[:n]:
        if not isinstance(url, str) or not url.lower().startswith(("http://", "https://")):
            continue
        out.append({"title": _TAG_RE.sub("", title or "")[:200], "url": url,
                    "snippet": _TAG_RE.sub("", snippet or "")[:600]})
    return out
