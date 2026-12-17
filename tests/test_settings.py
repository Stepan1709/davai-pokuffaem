import pytest

from davai_pokuffaem.settings import Settings


def test_app_env_is_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")

    assert Settings().app_env == "test"
