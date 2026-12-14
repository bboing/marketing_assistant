import json

from app.agent import loop


class FakeToolbox:
    def __init__(self):
        self.sources, self.artifacts, self.calls = [], [], []

    def call(self, name, args):
        self.calls.append((name, args))
        if name == "run_sql":
            self.sources.append({"filename": "매출.xlsx", "locator": "시트 '11월'"})
            return {"columns": ["증감률"], "rows": [[32.0]]}
        return {"error": f"알 수 없는 도구: {name}"}


class ScriptedLLM:
    def __init__(self, script):
        self.script, self.seen = list(script), []

    def chat(self, messages, tools=None, purpose="agent", **_):
        self.seen.append([m["role"] for m in messages])
        return self.script.pop(0)


def _call(name, args, cid="c1"):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def test_tool_then_answer():
    llm = ScriptedLLM([_call("run_sql", {"sql": "SELECT 1 FROM t1"}),
                       {"role": "assistant", "content": "32% 증가했습니다."}])
    tb = FakeToolbox()
    out = loop.run("강남 매출 증감률?", tb, llm)
    assert out["answer"] == "32% 증가했습니다."
    assert out["sources"][0]["filename"] == "매출.xlsx"
    assert out["steps"] == [{"tool": "run_sql", "args": {"sql": "SELECT 1 FROM t1"},
                             "ok": True, "error": None}]
    assert llm.seen[1] == ["system", "user", "assistant", "tool"]


def test_tool_error_is_reported_to_model_and_recorded():
    llm = ScriptedLLM([_call("nope", {}), {"role": "assistant", "content": "확인 불가"}])
    out = loop.run("q", FakeToolbox(), llm)
    assert out["steps"][0]["ok"] is False


def test_bad_arguments_do_not_crash():
    bad = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "run_sql", "arguments": "{not json"}}]}
    out = loop.run("q", FakeToolbox(), ScriptedLLM([bad, {"role": "assistant", "content": "끝"}]))
    assert out["steps"][0]["error"] == "인자 JSON 해석 실패"


def test_gives_up_after_max_steps():
    llm = ScriptedLLM([_call("run_sql", {"sql": "x"}, f"c{i}") for i in range(3)])
    out = loop.run("q", FakeToolbox(), llm, max_steps=3)
    assert out["answer"] == loop.GIVE_UP and len(out["steps"]) == 3


def test_thinking_blocks_are_passed_back_with_tool_results():
    # 사고가 켜진 모델(Opus 5.5)은 도구 결과를 돌려줄 때 직전 응답의 사고 블록이 있어야 한다
    first = _call("run_sql", {"sql": "SELECT 1 FROM t1"})
    first["thinking_blocks"] = [{"type": "thinking", "thinking": "", "signature": "sig"}]
    first["reasoning_content"] = ""

    class Capture(ScriptedLLM):
        def chat(self, messages, tools=None, purpose="agent", **_):
            self.last = [dict(m) for m in messages]
            return super().chat(messages, tools, purpose)

    llm = Capture([first, {"role": "assistant", "content": "끝"}])
    loop.run("q", FakeToolbox(), llm)
    assistant = [m for m in llm.last if m["role"] == "assistant"][0]
    assert assistant["thinking_blocks"] == [{"type": "thinking", "thinking": "", "signature": "sig"}]
    assert "_usage" not in assistant


def test_usage_is_summed_across_calls_and_not_sent_back():
    a = _call("run_sql", {"sql": "SELECT 1 FROM t1"})
    a["_usage"] = {"prompt_tokens": 100, "completion_tokens": 20, "model": "m1"}
    b = {"role": "assistant", "content": "끝",
         "_usage": {"prompt_tokens": 150, "completion_tokens": 30, "model": "m2"}}
    out = loop.run("q", FakeToolbox(), ScriptedLLM([a, b]))
    u = out["usage"]
    assert (u["llm_calls"], u["prompt_tokens"], u["completion_tokens"], u["model"]) == (2, 250, 50, "m2")
    assert u["duration_ms"] >= 0


def test_usage_defaults_to_zero_when_gateway_reports_none():
    out = loop.run("q", FakeToolbox(), ScriptedLLM([{"role": "assistant", "content": "끝"}]))
    assert out["usage"]["llm_calls"] == 1 and out["usage"]["prompt_tokens"] == 0


def test_system_prompt_states_today_for_relative_periods():
    from datetime import date

    class Capture(ScriptedLLM):
        def chat(self, messages, tools=None, purpose="agent", **_):
            self.system = messages[0]["content"]
            return super().chat(messages, tools, purpose)

    llm = Capture([{"role": "assistant", "content": "끝"}])
    loop.run("지난달 매출?", FakeToolbox(), llm, today=date(2026, 12, 14))
    assert "오늘은 2026-12-14" in llm.system and "list_tables" in llm.system


def test_charts_made_during_the_run_are_returned():
    tb = FakeToolbox()
    tb.charts = [{"id": "c1", "type": "bar", "title": "t", "spec": {}}]
    out = loop.run("q", tb, ScriptedLLM([{"role": "assistant", "content": "끝"}]))
    assert out["charts"] == tb.charts
    assert loop.run("q", FakeToolbox(), ScriptedLLM([{"role": "assistant", "content": "끝"}]))["charts"] == []


def test_system_prompt_limits_chart_promises():
    text = loop.system_prompt(web=False)
    assert "create_chart" in text and "없는 기능을 약속하지 않습니다" in text
