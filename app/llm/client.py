"""LLM·임베딩 클라이언트 (OpenAI 호환 게이트웨이 전제).

모델 배치: 판단·도구 호출·SQL·생성 = 고급 모델. LIGHT_PURPOSES 에 적힌 저위험 배치 작업만 경량 모델.
"""
import logging
import time

import httpx

from app.config import settings

log = logging.getLogger("ma.llm")

EMBED_TIMEOUT_S = 15
EMBED_CONNECT_TIMEOUT_S = 3      # 닿지 않는 주소(사내망 밖)에서 오래 붙잡히지 않게
EMBED_COOLDOWN_S = 300


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self):
        self._embed_down_until = 0.0

    def model_for(self, purpose: str) -> str:
        light = {p.strip() for p in settings.LIGHT_PURPOSES.split(",") if p.strip()}
        if settings.MODEL_LIGHT and purpose in light:
            return settings.MODEL_LIGHT
        return settings.MODEL_PREMIUM

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             purpose: str = "agent", max_tokens: int = 4096, timeout: float | None = None) -> dict:
        """assistant 메시지(dict)를 돌려준다. tool_calls 가 있으면 호출부가 실행한다.

        `_usage` 키에 이 호출의 토큰 수와 실제로 응답한 모델명을 싣는다(게이트웨이가 폴백하면
        요청한 이름과 다를 수 있다). 호출부는 다음 요청에 싣기 전에 이 키를 떼어 낸다.
        """
        if not settings.LLM_BASE_URL:
            raise LLMError("LLM_BASE_URL 미설정")
        body = {"model": self.model_for(purpose), "messages": messages, "max_tokens": max_tokens}
        if tools:
            body["tools"] = tools
        try:
            r = httpx.post(f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions", json=body,
                           headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                           timeout=timeout or settings.LLM_TIMEOUT)
            r.raise_for_status()
            data = r.json()
            msg = data["choices"][0]["message"]
            u = data.get("usage") or {}
            msg["_usage"] = {"prompt_tokens": int(u.get("prompt_tokens") or 0),
                             "completion_tokens": int(u.get("completion_tokens") or 0),
                             "model": str(data.get("model") or body["model"])}
            return msg
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as e:
            raise LLMError(f"LLM 호출 실패: {type(e).__name__}") from e

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """실패·미설정이면 None — 호출부는 키워드 검색으로 계속한다(경고는 남긴다)."""
        if not settings.EMBED_BASE_URL or not texts:
            return None
        if time.monotonic() < self._embed_down_until:      # 차단기: 실패 직후에는 다시 두드리지 않는다
            return None
        try:
            r = httpx.post(f"{settings.EMBED_BASE_URL.rstrip('/')}/embeddings",
                           json={"model": settings.EMBED_MODEL, "input": texts},
                           headers={"Authorization": f"Bearer {settings.EMBED_API_KEY}"},
                           timeout=httpx.Timeout(EMBED_TIMEOUT_S, connect=EMBED_CONNECT_TIMEOUT_S))
            r.raise_for_status()
            return [d["embedding"] for d in r.json()["data"]]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            self._embed_down_until = time.monotonic() + EMBED_COOLDOWN_S
            log.warning("임베딩 실패(%s) → %d초간 키워드 검색만 사용", type(e).__name__, EMBED_COOLDOWN_S)
            return None
