import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def clear_setting_environment(monkeypatch):
    for name in ("DATABASE_URL", "REDIS_URL", "APP_ENV", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)


def test_passwordless_local_defaults():
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value() == (
        "postgresql+psycopg://localhost/clauselens"
    )
    assert settings.redis_url.get_secret_value() == "redis://localhost:6379/0"
    assert settings.app_env == "local"
    assert settings.log_level == "INFO"
    assert "localhost" not in repr(settings)


def test_dotenv_loading_and_environment_precedence(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite+pysqlite:///:memory:\n"
        "REDIS_URL=redis://localhost:6380/2\nAPP_ENV=test\nLOG_LEVEL=DEBUG\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    settings = Settings(_env_file=env_file)
    assert settings.database_url.get_secret_value() == "sqlite+pysqlite:///:memory:"
    assert settings.redis_url.get_secret_value() == "redis://localhost:6380/2"
    assert settings.app_env == "test"
    assert settings.log_level == "WARNING"


@pytest.mark.parametrize("values", [
    {"app_env": "unknown"}, {"log_level": "verbose"},
])
def test_invalid_environment_or_log_level_is_rejected(values):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)
