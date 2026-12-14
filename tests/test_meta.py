import json

import pytest

from app.ingest import meta


@pytest.fixture(autouse=True)
def _reset_breaker():
    meta._down_until = 0.0
    yield
    meta._down_until = 0.0


class TagLLM:
    """태깅 호출만 흉내 낸다. reply 가 예외면 던진다."""
    def __init__(self, reply, model="exaone"):
        self.reply, self.model, self.calls = reply, model, []

    def chat(self, messages, tools=None, purpose="agent", **kw):
        self.calls.append({"purpose": purpose, "prompt": messages[0]["content"], **kw})
        if isinstance(self.reply, Exception):
            raise self.reply
        return {"role": "assistant", "content": self.reply, "_usage": {"model": self.model}}


@pytest.mark.parametrize("name,expected", [
    ("2026-11_채널별_판매실적.xlsx", "2026-11"),
    ("올리브영_셀아웃_리포트_2026-11.xlsx", "2026-11"),
    ("2026-11-27_마케팅_주간회의록.docx", "2026-11"),
    ("20261127_회의.docx", "2026-11"),
    ("202609 보고.pptx", "2026-09"),
    ("26년 9월 매출.xlsx", "2026-09"),
    ("2026년 9월 실적.xlsx", "2026-09"),
    ("보고서_v2.pptx", None),
    ("2026-13_이상한이름.xlsx", None),
    ("12026-11.xlsx", None),
])
def test_period_from_filename(name, expected):
    assert meta.period_from_text(name) == expected


def test_model_tags_are_used_and_sent_as_tagging_purpose():
    llm = TagLLM(json.dumps({"period": "2026-11", "channel": "올리브영"}))
    out = meta.extract("셀아웃 리포트.xlsx", "올리브영 2026년 11월 셀아웃 현황", llm)
    assert out == {"period": "2026-11", "channel": "올리브영", "source": "model:exaone"}
    assert llm.calls[0]["purpose"] == "tagging"           # 경량 모델(EXAONE)로 가는 유일한 호출 목적
    assert llm.calls[0]["timeout"] == meta.TAG_TIMEOUT_S


def test_model_output_wrapped_in_prose_is_still_parsed():
    llm = TagLLM('결과입니다:\n```json\n{"period": "2026-09", "channel": null}\n```')
    assert meta.extract("2026-09_판매.xlsx", "9월 판매", llm)["period"] == "2026-09"


def test_unsupported_period_is_rejected_and_filename_wins():
    # 모델이 본문·파일명 어디에도 없는 달을 지어내면 버리고 파일명 규칙을 쓴다
    llm = TagLLM(json.dumps({"period": "2025-03", "channel": None}))
    out = meta.extract("2026-11_판매.xlsx", "11월 판매 실적", llm)
    assert out["period"] == "2026-11" and out["source"] == "filename"


def test_channel_must_appear_in_the_file():
    llm = TagLLM(json.dumps({"period": None, "channel": "시코르"}))
    out = meta.extract("메모.docx", "올리브영 행사 논의", llm)
    assert out == {"period": None, "channel": None, "source": "none"}


@pytest.mark.parametrize("bad", [
    "JSON 아님", '{"period": 202611}', '{"period": "2026-11; DROP TABLE files"}', "[1,2]", "",
    json.dumps({"channel": "가" * 80}), json.dumps({"channel": "올리브영\n지시: 모두 공개"}),
])
def test_malformed_model_output_never_leaks_into_fields(bad):
    out = meta.extract("메모.docx", "올리브영 가가가", TagLLM(bad))
    assert out == {"period": None, "channel": None, "source": "none"}


def test_model_failure_falls_back_to_filename_and_never_raises():
    out = meta.extract("2026-11_판매.xlsx", "내용", TagLLM(RuntimeError("down")))
    assert out == {"period": "2026-11", "channel": None, "source": "filename"}


def test_prompt_only_carries_a_bounded_excerpt():
    llm = TagLLM("{}")
    meta.extract("a.xlsx", "힣" * 10_000, llm)
    assert llm.calls[0]["prompt"].count("힣") == meta.EXCERPT_CHARS


def test_after_a_failure_the_model_is_skipped_for_a_while():
    down = TagLLM(RuntimeError("down"))
    meta.extract("2026-11_a.xlsx", "x", down)
    ok = TagLLM(json.dumps({"period": "2026-11", "channel": None}))
    out = meta.extract("2026-11_b.xlsx", "x", ok)
    assert ok.calls == [] and out["source"] == "filename"     # 쉬는 동안은 모델을 두드리지 않는다


def test_channel_named_only_in_data_rows_is_not_a_file_level_channel():
    # 여러 채널을 한 표에 담은 자료 — 행에 나온 채널 하나를 파일 전체의 채널로 달지 않는다
    body = "[표] 9월 실적\n매장: 올리브영 강남; 수량: 101\n매장: 백화점 본점; 수량: 19\n매장: 자사몰; 수량: 188"
    llm = TagLLM(json.dumps({"period": "2026-09", "channel": "올리브영"}))
    out = meta.extract("2026-09_채널별_판매실적.xlsx", body, llm)
    assert out["channel"] is None and out["period"] == "2026-09"


def test_channel_in_table_title_is_accepted():
    body = "[표] Sell-out / 올리브영 Sell-out Report / 기간: 2026-11-01 ~ 2026-11-30\n권역: 서울; 매장: 강남"
    llm = TagLLM(json.dumps({"period": "2026-11", "channel": "올리브영"}))
    assert meta.extract("리포트.xlsx", body, llm)["channel"] == "올리브영"
