"""Settings from the environment and `.env`. Constructed by the CLI when it needs them, never at import."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_HOME = Path.home() / ".predict"
ENV_FILES = ("~/.predict/.env", ".env")  # later wins, so a `.env` in the working directory overrides the home one


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, env_file_encoding="utf-8", extra="ignore")

    football_data_org_token: str
    odds_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    kev_url: str = "http://127.0.0.1:8009"  # the local Kev server (scripts/kev-serve.sh); empty turns Kev off
    kev_model: str = "kev-4b"
    predict_home: Path = DEFAULT_HOME

    @field_validator("predict_home")
    @classmethod
    def _expand_home(cls, path: Path) -> Path:
        return path.expanduser()
