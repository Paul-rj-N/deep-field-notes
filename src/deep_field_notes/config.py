"""Load the YAML configuration and validate it."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """Raised when config.yaml is missing or invalid."""


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    limit: int = 5


@dataclass(frozen=True)
class NewsletterSettings:
    lookback_days: int = 7
    max_candidates: int = 20
    default_selection: int = 10
    summary_sentences: int = 3
    topic_balance: bool = True
    exclude_keywords: tuple[str, ...] = ()
    exclude_url_parts: tuple[str, ...] = ()


@dataclass(frozen=True)
class HeroSettings:
    feed_url: str
    credit: str = "NASA"


@dataclass(frozen=True)
class AppConfig:
    name: str
    tagline: str
    description: str
    base_url: str
    newsletter: NewsletterSettings
    hero: HeroSettings
    sources: tuple[Source, ...]
    path: Path

    @property
    def source_names(self) -> tuple[str, ...]:
        return tuple(source.name for source in self.sources)


def _positive_int(value: Any, field_name: str, default: int) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field_name} must be an integer.") from exc
    if parsed < 1:
        raise ConfigError(f"{field_name} must be greater than zero.")
    return parsed


def _bool(value: Any, field_name: str, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ConfigError(f"{field_name} must be true or false.")


def _string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ConfigError(f"{field_name} must be a list of strings.")
    return tuple(str(item).strip() for item in value if str(item).strip())


def load_app_config(path: str | Path) -> AppConfig:
    config_path = Path(path).expanduser()
    if not config_path.exists():
        raise ConfigError(f"Config file not found: {config_path}")

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("Config root must be a mapping.")

    app_raw = raw.get("app") or {}
    newsletter_raw = raw.get("newsletter") or {}
    hero_raw = raw.get("hero") or {}
    sources_raw = raw.get("sources")

    if not isinstance(app_raw, dict):
        raise ConfigError("'app' must be a mapping.")
    if not isinstance(newsletter_raw, dict):
        raise ConfigError("'newsletter' must be a mapping.")
    if not isinstance(hero_raw, dict):
        raise ConfigError("'hero' must be a mapping.")
    if not isinstance(sources_raw, list) or not sources_raw:
        raise ConfigError("'sources' must be a non-empty list.")

    name = str(app_raw.get("name") or "Deep Field Notes").strip()
    tagline = str(app_raw.get("tagline") or "Space, explained for the rest of us.").strip()
    description = str(app_raw.get("description") or "").strip()
    base_url = str(os.environ.get("BASE_URL") or app_raw.get("base_url") or "http://127.0.0.1:5000").strip()

    newsletter = NewsletterSettings(
        lookback_days=_positive_int(newsletter_raw.get("lookback_days"), "newsletter.lookback_days", 7),
        max_candidates=_positive_int(newsletter_raw.get("max_candidates"), "newsletter.max_candidates", 20),
        default_selection=_positive_int(newsletter_raw.get("default_selection"), "newsletter.default_selection", 10),
        summary_sentences=_positive_int(newsletter_raw.get("summary_sentences"), "newsletter.summary_sentences", 3),
        topic_balance=_bool(newsletter_raw.get("topic_balance"), "newsletter.topic_balance", True),
        exclude_keywords=_string_tuple(
            newsletter_raw.get("exclude_keywords"), "newsletter.exclude_keywords"
        ),
        exclude_url_parts=_string_tuple(
            newsletter_raw.get("exclude_url_parts"), "newsletter.exclude_url_parts"
        ),
    )

    hero_feed = str(hero_raw.get("feed_url") or "").strip()
    if not hero_feed:
        raise ConfigError("'hero.feed_url' is required.")
    hero = HeroSettings(feed_url=hero_feed, credit=str(hero_raw.get("credit") or "NASA").strip())

    sources: list[Source] = []
    seen: set[str] = set()
    for index, item in enumerate(sources_raw, start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"sources[{index}] must be a mapping.")
        url = str(item.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            raise ConfigError(f"sources[{index}].url must start with http:// or https://.")
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            Source(
                name=str(item.get("name") or url).strip() or url,
                url=url,
                limit=_positive_int(item.get("limit"), f"sources[{index}].limit", 5),
            )
        )

    if not sources:
        raise ConfigError("At least one unique source is required.")

    return AppConfig(
        name=name,
        tagline=tagline,
        description=description,
        base_url=base_url.rstrip("/"),
        newsletter=newsletter,
        hero=hero,
        sources=tuple(sources),
        path=config_path.resolve(),
    )
