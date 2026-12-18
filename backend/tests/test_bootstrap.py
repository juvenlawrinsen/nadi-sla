"""Offline checks for settings, UTC partition boundaries and seed metadata."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from nadi.config import Settings
from nadi.db.migrate import month_bounds
from nadi.probe.seeds import TARGETS


def test_settings_from_shared_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("DATABASE_URL", "ADMIN_TOKEN", "CORS_ORIGINS"):
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://user:test-password@db.invalid/nadi\n"
        "ADMIN_TOKEN=test-token\n"
        'CORS_ORIGINS=["http://localhost:3000"]\n'
        "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert settings.require_database_url().endswith("@db.invalid/nadi")
    assert settings.cors_origins == ["http://localhost:3000"]
    assert "test-password" not in repr(settings)
    assert "test-token" not in repr(settings)


@pytest.mark.parametrize("url", ["", "   ", "https://example.org"])
def test_database_url_required(url: str) -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(_env_file=None, database_url=url).require_database_url()


def test_invalid_timeout() -> None:
    with pytest.raises(ValidationError, match="tcp_timeout"):
        Settings(_env_file=None, tcp_timeout=0)


def test_year_rollover_uses_utc() -> None:
    local = datetime(2027, 1, 1, 0, 30, tzinfo=timezone(timedelta(hours=7)))
    assert month_bounds(local) == (
        datetime(2026, 12, 1, tzinfo=timezone.utc),
        datetime(2027, 1, 1, tzinfo=timezone.utc),
    )


def test_leap_day() -> None:
    assert month_bounds(datetime(2028, 2, 29, 23, 59, tzinfo=timezone.utc)) == (
        datetime(2028, 2, 1, tzinfo=timezone.utc),
        datetime(2028, 3, 1, tzinfo=timezone.utc),
    )


def test_naive_timestamp_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        month_bounds(datetime(2026, 1, 1))


def test_curated_targets() -> None:
    assert len(TARGETS) == len({target.slug for target in TARGETS}) == 16
    assert len({target.url for target in TARGETS}) == 16
    assert all(target.url.startswith("https://") for target in TARGETS)
    assert Counter(target.category for target in TARGETS) == {
        "Indonesia Public": 4,
        "Cloud & DNS": 4,
        "Developer Ecosystem": 4,
        "Global Core": 4,
    }
    assert {target.slug: target.accept for target in TARGETS if target.accept} == {
        "cloudflare-dns": "application/dns-json",
    }
