import pytest

from app import websearch
from app.agent import loop
from app.agent.tools import Toolbox, WEB_TOOL_SPEC
from app.auth import User


@pytest.mark.parametrize("q", ["테슬라 CEO", "2026 뷰티 디바이스 시장 전망", "올리브영 11월 세일 일정", "홈 뷰티 기기 트렌드 2027"])
def test_public_keywords_pass(q):
    assert websearch.check_query(q) == q


@pytest.mark.parametrize("q", [
    "올리브영 강남 갈바닉 부스터 매출 17,064 업계 평균",     # 사내 수치(쉼표)
    "홍대점 전월비 -14.7% 이유",                              # 사내 증감률(소수)
    "프라엘 매출 33804 비교",                                 # 4자리 이상 숫자
    "2026-11_채널별_판매실적.xlsx 내용",                      # 파일명
    "가 " * 20,                                               # 너무 긺
    "",
])
def test_leaky_or_bad_queries_blocked(q):
    with pytest.raises(websearch.BlockedQuery):
        websearch.check_query(q)


def test_verbatim_internal_text_blocked():
    internal = "홍대점 갈바닉 부스터 부진은 경쟁 브랜드 팝업 영향으로 보고, 12월 둘째 주에 체험존을 홍대로 확대한다."
    with pytest.raises(websearch.BlockedQuery):
        websearch.check_query("12월 둘째 주에 체험존을 홍대로 확대", internal)
    assert websearch.check_query("뷰티 디바이스 체험존 마케팅 사례", internal)


class _LLM:
    def __init__(self, script): self.script, self.tools = list(script), []
    def chat(self, messages, tools=None, purpose="agent", **_):
        self.tools.append([t["function"]["name"] for t in tools]); self.system = messages[0]["content"]
        return self.script.pop(0)
    def embed(self, texts): return None


def _call(name, args):
    import json
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c", "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


def test_web_tool_only_offered_when_enabled(monkeypatch):
    sent = []
    monkeypatch.setattr(websearch, "search", lambda q: sent.append(q) or [{"title": "T", "url": "https://e.com", "snippet": "s"}])
    tb = Toolbox(User("u", [1]), _LLM([]))
    llm = _LLM([_call("web_search", {"query": "테슬라 CEO"}), {"role": "assistant", "content": "답"}])
    out = loop.run("테슬라 CEO?", tb, llm, web=True)
    assert "web_search" in llm.tools[0] and sent == ["테슬라 CEO"]
    assert out["web"] == {"queries": ["테슬라 CEO"], "sources": [{"title": "T", "url": "https://e.com"}]}

    tb2, llm2 = Toolbox(User("u", [1]), _LLM([])), _LLM([_call("web_search", {"query": "테슬라 CEO"}),
                                                        {"role": "assistant", "content": "확인 불가"}])
    out2 = loop.run("테슬라 CEO?", tb2, llm2, web=False)
    assert "web_search" not in llm2.tools[0] and len(sent) == 1          # 꺼져 있으면 호출해도 나가지 않는다
    assert out2["steps"][0]["ok"] is False and "웹 검색이 꺼져" in llm2.system


def test_blocked_query_never_leaves(monkeypatch):
    sent = []
    monkeypatch.setattr(websearch, "search", lambda q: sent.append(q) or [])
    tb = Toolbox(User("u", [1]), _LLM([]))
    llm = _LLM([_call("web_search", {"query": "강남 매출 17,064 업계 평균"}), {"role": "assistant", "content": "답"}])
    out = loop.run("q", tb, llm, web=True)
    assert sent == [] and out["web"]["queries"] == [] and "수치" in out["steps"][0]["error"]
