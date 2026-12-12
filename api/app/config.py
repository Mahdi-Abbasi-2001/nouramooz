from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "dev-secret"
    jwt_expire_minutes: int = 60 * 24 * 30
    dev_otp_code: str = "12345"
    admin_phones: str = ""

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_vision_model: str = ""
    embedding_model: str = ""  # empty or "local": on-device character-trigram similarity

    ocr_engine: str = "vision_llm"
    jobs_inline: bool = False  # run jobs in-process (dev/tests) instead of the RQ worker
    bot_secret: str = "dev-bot-secret"
    jobs_sync: bool = False  # tests only: finish the job before the request returns

    upload_dir: str = "./data/uploads"
    web_base_url: str = "http://localhost:3000"

    @property
    def admin_phone_set(self) -> set[str]:
        return {p.strip() for p in self.admin_phones.split(",") if p.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
