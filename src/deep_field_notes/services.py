"""Edition-building services."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from .config import AppConfig
from .constants import STATUS_DRAFT, TOPIC_SLUGS
from .fetcher import Candidate, Hero, fetch_candidates, fetch_hero, normalize_url
from .models import Article, Edition, db
from .summarize import split_sentences, summarize_and_why
from .tagging import classify
from .text import ends_sentence, is_quote_only, normalize_title, similar_titles, title_tokens


class EditionError(RuntimeError):
    """Raised when an edition cannot be built."""


def format_long_date(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    local = value.astimezone()
    return f"{local.strftime('%B')} {local.day}, {local.year}"


def _fallback_hero(candidates: list[Candidate]) -> Hero | None:
    candidate = next((item for item in candidates if item.image_url), None)
    if not candidate:
        return None
    return Hero(
        title=candidate.title,
        image_url=candidate.image_url or "",
        link=candidate.url,
        credit=candidate.source,
        explanation="",
    )


def _without_hero(candidates: list[Candidate], hero: Hero | None) -> list[Candidate]:
    """Drop the story used as the hero so it does not appear twice."""
    if hero is None:
        return candidates

    hero_url = normalize_url(hero.link) if hero.link else ""
    hero_title = normalize_title(hero.title)
    hero_tokens = title_tokens(hero.title)

    kept: list[Candidate] = []
    for candidate in candidates:
        if hero_url and normalize_url(candidate.url) == hero_url:
            continue
        if hero_title and normalize_title(candidate.title) == hero_title:
            continue
        if hero_tokens and similar_titles(hero_tokens, title_tokens(candidate.title)) >= 0.85:
            continue
        kept.append(candidate)

    # Never let deduplication empty the pool.
    return kept or candidates


def _candidate_quality(
    candidate: Candidate, now: datetime, summary: str | None = None
) -> float:
    """A rough editorial score: substance, recency, and a real summary."""
    score = 0.0
    summary = (candidate.summary if summary is None else summary or "").strip()
    length = len(summary)

    if length >= 160:
        score += 3
    elif length >= 90:
        score += 2
    elif length >= 45:
        score += 1
    else:
        score -= 3

    if is_quote_only(summary):
        score -= 4

    if summary and not ends_sentence(summary):
        score -= 2

    sentence_count = len(split_sentences(summary))
    if sentence_count >= 3:
        score += 1
    elif sentence_count <= 1:
        score -= 1

    if candidate.image_url:
        score += 0.5

    word_count = len(candidate.title.split())
    if 5 <= word_count <= 16:
        score += 1
    elif word_count > 22:
        score -= 1

    # Personnel and obituary stories are legitimate but rarely the most useful
    # item in a general-audience digest, so they rank below mission news.
    if re.search(
        r"\b(retires?|retirement|obituary|dies at|passed away|steps down|stepping down)\b",
        candidate.title,
        re.IGNORECASE,
    ):
        score -= 1.5

    published = candidate.published_at
    if published is None:
        score -= 1.5
    else:
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        age_hours = (now - published).total_seconds() / 3600
        if age_hours <= 24:
            score += 2
        elif age_hours <= 72:
            score += 1

    return score


def _select_defaults(
    prepared: list[tuple[Candidate, str, str, str]],
    count: int,
    *,
    balance: bool,
    now: datetime,
) -> set[int]:
    """Choose the default selection, optionally balancing across topics."""
    if count <= 0:
        return set()
    if count >= len(prepared):
        return set(range(len(prepared)))

    quality = [
        _candidate_quality(candidate, now, summary)
        for candidate, _topic, summary, _why in prepared
    ]
    order = sorted(range(len(prepared)), key=lambda index: quality[index], reverse=True)

    if not balance:
        return set(order[:count])

    by_topic: dict[str, list[int]] = {slug: [] for slug in TOPIC_SLUGS}
    for index in order:
        by_topic[prepared[index][1]].append(index)

    base, remainder = divmod(count, len(TOPIC_SLUGS))
    chosen: set[int] = set()
    for position, slug in enumerate(TOPIC_SLUGS):
        quota = base + (1 if position < remainder else 0)
        chosen.update(by_topic[slug][:quota])

    # If a topic is thin, fill the gap with the best remaining stories.
    if len(chosen) < count:
        for index in order:
            if index not in chosen:
                chosen.add(index)
                if len(chosen) == count:
                    break

    return chosen


def build_edition(
    config: AppConfig,
    candidates: list[Candidate],
    hero: Hero | None = None,
    *,
    now: datetime | None = None,
    title: str | None = None,
    is_demo: bool = False,
) -> Edition:
    """Persist a new draft edition from already-fetched candidates."""
    now = now or datetime.now(timezone.utc)
    if not candidates:
        raise EditionError("No stories were found for this edition.")

    hero = hero or _fallback_hero(candidates)
    candidates = _without_hero(candidates, hero)
    if not candidates:
        raise EditionError("No stories were found for this edition.")

    edition = Edition(
        title=title or f"{config.name} — {format_long_date(now)}",
        status=STATUS_DRAFT,
        is_demo=is_demo,
    )
    if hero:
        edition.hero_image_url = hero.image_url
        edition.hero_title = hero.title
        edition.hero_link = hero.link
        edition.hero_credit = hero.credit
        edition.hero_explanation = hero.explanation

    prepared: list[tuple[Candidate, str, str, str]] = []
    used_why: set[str] = set()
    for candidate in candidates:
        topic = classify(candidate.title, candidate.summary)
        summary, why = summarize_and_why(
            candidate.summary,
            topic,
            title=candidate.title,
            max_sentences=config.newsletter.summary_sentences,
            avoid_why=used_why,
        )
        used_why.add(why)
        prepared.append((candidate, topic, summary, why))

    default_selection = min(config.newsletter.default_selection, len(prepared))
    selected = _select_defaults(
        prepared,
        default_selection,
        balance=config.newsletter.topic_balance,
        now=now,
    )

    db.session.add(edition)
    db.session.flush()

    for position, (candidate, topic, summary, why) in enumerate(prepared):
        edition.articles.append(
            Article(
                title=candidate.title,
                url=candidate.url,
                source=candidate.source,
                topic=topic,
                summary=summary,
                why_it_matters=why,
                published_at=candidate.published_at,
                image_url=candidate.image_url,
                selected=position in selected,
                position=position,
            )
        )

    db.session.commit()
    return edition


def create_edition(
    config: AppConfig,
    *,
    now: datetime | None = None,
) -> Edition:
    """Fetch live stories and build a draft edition."""
    hero = fetch_hero(config.hero)
    candidates = fetch_candidates(config, now=now)
    if not candidates:
        raise EditionError(
            "No stories came back from the feeds. Check your connection or widen lookback_days."
        )
    return build_edition(config, candidates, hero, now=now)
