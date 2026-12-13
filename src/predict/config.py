"""Settings (spec §3): pydantic-settings over `~/.predict/.env`, then `./.env` (later wins). Env vars beat both.

Built by the composition root, never at import.
"""

from pathlib import Path

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from predict.errors import Stop

PREDICT_HOME = Path.home() / ".predict"
ENV_FILES = ("~/.predict/.env", ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    football_data_org_token: str = Field(validation_alias="FOOTBALL_DATA_ORG_TOKEN")  # fixtures, required
    api_football_key: str = Field("", validation_alias="API_FOOTBALL_KEY")  # Second Opinion; empty → skipped
    claude_model: str = Field("sonnet", validation_alias="PREDICT_CLAUDE_MODEL")
    kev_url: str = Field("http://127.0.0.1:8009", validation_alias="KEV_URL")  # scripts/kev-serve.sh
    scorer_model: str = Field("haiku", validation_alias="PREDICT_SCORER_MODEL")  # Claude, when Kev is down
    obscura_path: str = Field("", validation_alias="OBSCURA_PATH")  # when `obscura` is not on PATH

    @property
    def home(self) -> Path:
        return PREDICT_HOME

    @property
    def cache_dir(self) -> Path:
        return PREDICT_HOME / "cache"


class _DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(validation_alias="DATABASE_URL")


def load_database_url() -> str:
    """DATABASE_URL alone, for commands that need the database but no API keys."""
    try:
        return _DatabaseSettings().database_url
    except ValidationError as exc:
        raise Stop("missing config: DATABASE_URL (set it in ~/.predict/.env)") from exc


def load_settings() -> Settings:
    """Settings, or a Stop naming the missing keys."""
    try:
        return Settings()
    except ValidationError as exc:
        missing = ", ".join(str(e["loc"][0]).upper() for e in exc.errors())
        raise Stop(f"missing config: {missing} (set it in ~/.predict/.env)") from exc
