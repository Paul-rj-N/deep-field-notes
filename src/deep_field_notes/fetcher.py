"""Fetch and normalise RSS/Atom stories plus the NASA image hero."""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import feedparser
import requests

from .config import AppConfig, HeroSettings, Source
from .filters import StoryFilter
from .text import clean_text, similar_titles, title_tokens

logger = logging.getLogger(__name__)

USER_AGENT = "DeepFieldNotes/0.1 (local newsletter demo)"
EPOCH = datetime.min.replace(tzinfo=timezone.utc)
MAX_SUMMARY_CHARS = 2400


class FetchError(RuntimeError):
    """Raised when a feed cannot be downloaded or parsed."""


@dataclass(frozen=True)
class Candidate:
    title: str
    url: str
    source: str
    summary: str
    published_at: datetime | None
    image_url: str | None = None


@dataclass(frozen=True)
class Hero:
    title: str
    image_url: str
    link: str
    credit: str
    explanation: str


class _TextExtractor(HTMLParser):
    _BLOCK_TAGS = {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip_depth += 1
        elif tag in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def html_to_text(html: str | None) -> str:
    if not html:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # pragma: no cover - defensive fallback
        return re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", parser.text()).strip()


def _download(url: str, timeout: int) -> bytes:
    response = requests.get(
        url,
        timeout=timeout,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    response.raise_for_status()
    return response.content


def _entry_datetime(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            try:
                return datetime(*value[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                continue
    return None


def _entry_summary(entry) -> str:
    """Pick the cleanest usable text the feed offers.

    Some feeds put a short teaser in ``summary`` and the full page in
    ``content``. Full pages often include navigation, so a substantive
    ``summary`` wins; otherwise the longest cleaned block is used.
    """
    teaser = ""
    for key in ("summary", "description"):
        value = entry.get(key)
        if value:
            teaser = clean_text(html_to_text(value))
            if teaser:
                break

    content_text = ""
    content = entry.get("content") or []
    if content:
        first = content[0]
        value = first.get("value") if isinstance(first, dict) else getattr(first, "value", "")
        if value:
            content_text = clean_text(html_to_text(value))

    if teaser and (len(teaser) >= 120 or not content_text):
        return teaser[:MAX_SUMMARY_CHARS]
    if content_text:
        return content_text[:MAX_SUMMARY_CHARS]
    return teaser[:MAX_SUMMARY_CHARS]


def _is_http_url(url: str) -> bool:
    return url.strip().lower().startswith(("http://", "https://"))


def _entry_image(entry, base_url: str) -> str | None:
    candidates: list[str] = []
    for key in ("media_content", "media_thumbnail"):
        for item in entry.get(key) or []:
            if isinstance(item, dict):
                url = item.get("url")
                if url:
                    candidates.append(url)

    for item in entry.get("enclosures") or []:
        if item.get("type", "").startswith("image/") and item.get("href"):
            candidates.append(item["href"])

    for item in entry.get("links") or []:
        if item.get("rel") == "enclosure" and item.get("type", "").startswith("image/"):
            url = item.get("href")
            if url:
                candidates.append(url)

    markup = entry.get("summary") or ""
    match = re.search(r"<img[^>]+src=[\"']([^\"']+)", markup, re.IGNORECASE)
    if match:
        candidates.append(match.group(1))

    for candidate in candidates:
        url = urljoin(base_url, candidate)
        if _is_http_url(url):
            return url
    return None


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", "", "")
    )


def parse_feed(
    payload: bytes,
    source: Source,
    *,
    lookback_days: int = 7,
    now: datetime | None = None,
    limit: int | None = None,
    story_filter: StoryFilter | None = None,
) -> list[Candidate]:
    """Parse a feed payload into candidates. Useful for tests."""
    parsed = feedparser.parse(payload)
    entries = getattr(parsed, "entries", None) or []
    if getattr(parsed, "bozo", 0) and not entries:
        raise FetchError(
            f"could not parse feed: {getattr(parsed, 'bozo_exception', 'unknown error')}"
        )

    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=lookback_days)
    max_items = limit if limit is not None else source.limit

    candidates: list[Candidate] = []
    for entry in entries:
        url = (entry.get("link") or "").strip()
        if not _is_http_url(url):
            continue

        published = _entry_datetime(entry)
        if published and published < cutoff:
            continue

        title = clean_text(html_to_text(entry.get("title") or "")) or "Untitled"
        summary = _entry_summary(entry)
        if story_filter is not None and not story_filter.allows(title, summary, url):
            continue

        candidates.append(
            Candidate(
                title=title,
                url=url,
                source=source.name,
                summary=summary,
                published_at=published,
                image_url=_entry_image(entry, url),
            )
        )
        if len(candidates) >= max_items:
            break
    return candidates


def fetch_source(
    source: Source,
    *,
    lookback_days: int = 7,
    timeout: int = 15,
    story_filter: StoryFilter | None = None,
    now: datetime | None = None,
) -> list[Candidate]:
    logger.debug("Fetching %s", source.url)
    try:
        payload = _download(source.url, timeout)
    except requests.RequestException as exc:
        raise FetchError(f"request failed: {exc}") from exc
    candidates = parse_feed(
        payload,
        source,
        lookback_days=lookback_days,
        now=now,
        story_filter=story_filter,
    )
    logger.info("%s: %d candidate(s)", source.name, len(candidates))
    return candidates


def _sort_key(candidate: Candidate) -> tuple[bool, datetime]:
    return (candidate.published_at is not None, candidate.published_at or EPOCH)


def fetch_candidates(
    config: AppConfig,
    *,
    timeout: int = 15,
    now: datetime | None = None,
) -> list[Candidate]:
    """Fetch every source concurrently, filter, dedupe, and cap the pool."""
    if not config.sources:
        return []

    story_filter = StoryFilter(
        extra_keywords=config.newsletter.exclude_keywords,
        extra_url_parts=config.newsletter.exclude_url_parts,
    )

    results: dict[int, list[Candidate]] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(config.sources))) as pool:
        futures = {
            pool.submit(
                fetch_source,
                source,
                lookback_days=config.newsletter.lookback_days,
                timeout=timeout,
                story_filter=story_filter,
                now=now,
            ): index
            for index, source in enumerate(config.sources)
        }
        for future, index in futures.items():
            try:
                results[index] = future.result()
            except Exception as exc:
                logger.warning("Skipping %s: %s", config.sources[index].name, exc)
                results[index] = []

    candidates: list[Candidate] = []
    for index in range(len(config.sources)):
        candidates.extend(results.get(index, []))

    candidates.sort(key=_sort_key, reverse=True)

    seen_urls: set[str] = set()
    seen_titles: list[set[str]] = []
    unique: list[Candidate] = []
    for candidate in candidates:
        key = normalize_url(candidate.url)
        if key in seen_urls:
            continue

        tokens = title_tokens(candidate.title)
        if tokens and any(similar_titles(tokens, other) >= 0.8 for other in seen_titles):
            logger.info("Skipping near-duplicate: %s", candidate.title)
            continue

        seen_urls.add(key)
        seen_titles.append(tokens)
        unique.append(candidate)

    return unique[: config.newsletter.max_candidates]


def fetch_hero(hero: HeroSettings, *, timeout: int = 15) -> Hero | None:
    """Fetch the latest NASA image that can act as the edition hero."""
    try:
        payload = _download(hero.feed_url, timeout)
    except requests.RequestException as exc:
        logger.warning("Hero feed unavailable: %s", exc)
        return None

    parsed = feedparser.parse(payload)
    for entry in getattr(parsed, "entries", []) or []:
        image_url = _entry_image(entry, entry.get("link") or hero.feed_url)
        if not image_url:
            continue
        return Hero(
            title=html_to_text(entry.get("title") or "").strip() or "Image of the week",
            image_url=image_url,
            link=(entry.get("link") or "").strip()
            if _is_http_url(entry.get("link") or "")
            else hero.feed_url,
            credit=hero.credit,
            explanation=html_to_text(entry.get("summary") or "")[:600],
        )

    logger.warning("Hero feed returned no image entries")
    return None
