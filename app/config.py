from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    DATABASE_URL: str = "postgresql://ma:ma@localhost:5434/ma"
    BLOB_DIR: str = "var/blobs"
    MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024

    # 인증 — 기본 닫힘. SSO 연동 전에는 개발 환경에서만 true.
    DEV_AUTH: bool = False

    # LLM (OpenAI 호환 게이트웨이)
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_TIMEOUT: int = 120
    MODEL_PREMIUM: str = "premium"
    MODEL_LIGHT: str = ""              # 비면 전부 고급 모델
    LIGHT_PURPOSES: str = "tagging"    # 쉼표 구분. 경량 모델로 보낼 호출 목적

    # 임베딩 — 비면 키워드 검색만
    EMBED_BASE_URL: str = ""
    EMBED_API_KEY: str = ""
    EMBED_MODEL: str = "wisenut/wise-vector-v1.0.0"

    AGENT_MAX_STEPS: int = 8

    # 웹 검색 — 비우면 기능 자체가 없다. 켜도 질문마다 사용자가 선택한 경우에만 쓴다.
    WEB_SEARCH_PROVIDER: str = ""      # tavily | brave
    WEB_SEARCH_API_KEY: str = ""
    WEB_SEARCH_MAX_RESULTS: int = 5
    PPTX_TEMPLATE: str = ""


settings = Settings()
