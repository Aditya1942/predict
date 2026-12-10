import pytest
from pydantic import ValidationError

from predict.config import ENV_FILES, Settings

ENV_NAMES = (
    "FOOTBALL_DATA_ORG_TOKEN",
    "API_FOOTBALL_KEY",
    "PREDICT_CLAUDE_MODEL",
    "KEV_URL",
    "PREDICT_SCORER_MODEL",
    "OBSCURA_PATH",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


def test_defaults(monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_ORG_TOKEN", "tok")
    s = Settings(_env_file=None)
    assert s.football_data_org_token == "tok"
    assert s.api_football_key == ""
    assert s.claude_model == "sonnet"
    assert s.kev_url == "http://127.0.0.1:8009"
    assert s.scorer_model == "haiku"
    assert s.obscura_path == ""


def test_token_is_required():
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_env_names(monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_ORG_TOKEN", "tok")
    monkeypatch.setenv("API_FOOTBALL_KEY", "af")
    monkeypatch.setenv("PREDICT_CLAUDE_MODEL", "opus")
    monkeypatch.setenv("KEV_URL", "http://kev:1")
    monkeypatch.setenv("PREDICT_SCORER_MODEL", "sonnet")
    monkeypatch.setenv("OBSCURA_PATH", "/opt/obscura")
    s = Settings(_env_file=None)
    assert (s.api_football_key, s.claude_model, s.kev_url, s.scorer_model, s.obscura_path) == (
        "af",
        "opus",
        "http://kev:1",
        "sonnet",
        "/opt/obscura",
    )


def test_home_env_file_then_local_env_file_later_wins(tmp_path):
    home = tmp_path / "home.env"
    local = tmp_path / "local.env"
    home.write_text("FOOTBALL_DATA_ORG_TOKEN=home\nAPI_FOOTBALL_KEY=home-af\n")
    local.write_text("FOOTBALL_DATA_ORG_TOKEN=local\n")
    s = Settings(_env_file=(home, local))
    assert s.football_data_org_token == "local"
    assert s.api_football_key == "home-af"


def test_default_env_files_are_home_then_cwd():
    assert ENV_FILES == ("~/.predict/.env", ".env")


def test_cache_dir_is_under_predict_home(monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_ORG_TOKEN", "tok")
    s = Settings(_env_file=None)
    assert s.cache_dir == s.home / "cache"
    assert s.home.name == ".predict"
