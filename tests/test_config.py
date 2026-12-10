"""Configuration loading tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from deep_field_notes.config import ConfigError, load_app_config

ROOT = Path(__file__).resolve().parents[1]


def test_loads_project_config():
    config = load_app_config(ROOT / "config.yaml")

    assert config.name == "Deep Field Notes"
    assert config.newsletter.lookback_days == 7
    assert config.newsletter.max_candidates == 20
    assert config.newsletter.default_selection == 10
    assert config.newsletter.topic_balance is True
    assert config.newsletter.exclude_keywords == ()
    assert len(config.sources) == 5


def test_loads_newsletter_exclusions(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """
app:
  name: Test
newsletter:
  topic_balance: false
  exclude_keywords: [sponsored, webinar]
  exclude_url_parts: ["/partner-content/"]
hero:
  feed_url: https://example.com/hero.xml
sources:
  - name: One
    url: https://example.com/feed/
""",
        encoding="utf-8",
    )

    config = load_app_config(path)

    assert config.newsletter.topic_balance is False
    assert config.newsletter.exclude_keywords == ("sponsored", "webinar")
    assert config.newsletter.exclude_url_parts == ("/partner-content/",)


def test_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError):
        load_app_config(tmp_path / "missing.yaml")


def test_duplicate_sources_are_removed(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """
app:
  name: Test
newsletter:
  lookback_days: 7
hero:
  feed_url: https://example.com/hero.xml
sources:
  - name: One
    url: https://example.com/feed/
  - name: Duplicate
    url: https://example.com/feed
""",
        encoding="utf-8",
    )

    config = load_app_config(path)

    assert [source.name for source in config.sources] == ["One"]


def test_rejects_empty_sources(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        """
app:
  name: Test
hero:
  feed_url: https://example.com/hero.xml
sources: []
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError):
        load_app_config(path)
