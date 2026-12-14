from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# values that have appeared in this public repository, so they protect nothing
PUBLIC_SECRETS = {"dev-secret", "dev-bot-secret", "change-me"}
MIN_SECRET = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Your own laptop and tests only. Anything else must set real secrets or the app won't start.
    dev_mode: bool = False

    database_url: str = "sqlite:///./dev.db"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = ""
    jwt_expire_minutes: int = 60 * 24 * 30
    dev_otp_code: str = ""  # a fixed login code; dev mode only
    admin_phones: str = ""
    # No SMS provider yet: show students their code on the login screen. Anyone who knows a student's
    # number can then sign in as them; admins and teachers still need the code from the server log.
    mock_sms: bool = False
    new_accounts_per_day: int = 200  # only limits mock mode, where accounts cost nothing to make

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_vision_model: str = ""
    embedding_model: str = ""  # empty or "local": on-device character-trigram similarity

    ocr_engine: str = "vision_llm"
    jobs_inline: bool = False  # run jobs in-process (dev/tests) instead of the RQ worker
    bot_secret: str = ""
    jobs_sync: bool = False  # tests only: finish the job before the request returns

    upload_dir: str = "./data/uploads"
    web_base_url: str = "http://localhost:3000"

    @model_validator(mode="after")
    def _safe_secrets(self):
        if self.dev_mode:
            self.jwt_secret = self.jwt_secret or "dev-secret"
            self.bot_secret = self.bot_secret or "dev-bot-secret"
            self.dev_otp_code = self.dev_otp_code or "12345"
            return self
        bad = [name for name, value in (("JWT_SECRET", self.jwt_secret), ("BOT_SECRET", self.bot_secret))
               if len(value) < MIN_SECRET or value in PUBLIC_SECRETS]
        if self.dev_otp_code:
            bad.append("DEV_OTP_CODE (must be empty)")
        if bad:
            raise ValueError(f"Unsafe settings: {', '.join(bad)}. Secrets need {MIN_SECRET}+ random characters "
                             "(openssl rand -hex 32). On your own computer only, set DEV_MODE=true.")
        return self

    @property
    def admin_phone_set(self) -> set[str]:
        return {p.strip() for p in self.admin_phones.split(",") if p.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
