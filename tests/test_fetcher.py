"""Feed parsing, filtering, and deduplication tests."""

from __future__ import annotations

from datetime import datetime, timezone

from deep_field_notes.config import Source
from deep_field_notes.fetcher import parse_feed

SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test feed</title>
    <item>
      <title>Webb finds a surprisingly mature galaxy</title>
      <link>https://example.com/story-one?utm_source=rss</link>
      <description><![CDATA[<p>A distant <strong>galaxy</strong> looks older than expected.</p>]]></description>
      <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Old story from last month</title>
      <link>https://example.com/old-story</link>
      <description>This should be filtered out.</description>
      <pubDate>Mon, 02 Nov 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def test_parse_feed_filters_old_and_cleans_html():
    source = Source(name="Test", url="https://example.com/feed", limit=10)
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)

    candidates = parse_feed(SAMPLE_RSS, source, lookback_days=7, now=now)

    assert [candidate.title for candidate in candidates] == [
        "Webb finds a surprisingly mature galaxy"
    ]
    assert candidates[0].summary == "A distant galaxy looks older than expected."
    assert candidates[0].published_at == datetime(2026, 12, 1, 10, tzinfo=timezone.utc)


def test_parse_feed_respects_limit():
    source = Source(name="Test", url="https://example.com/feed", limit=1)
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)

    candidates = parse_feed(SAMPLE_RSS, source, lookback_days=30, now=now)

    assert len(candidates) == 1


def test_parse_feed_does_not_require_dates():
    rss = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><item>
      <title>Undated story</title>
      <link>https://example.com/undated</link>
      <description>Still useful.</description>
    </item></channel></rss>
    """
    source = Source(name="Test", url="https://example.com/feed", limit=5)

    candidates = parse_feed(rss, source, lookback_days=7)

    assert len(candidates) == 1
    assert candidates[0].published_at is None


def test_parse_feed_skips_non_http_links():
    rss = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><item>
      <title>Bad link</title>
      <link>javascript:alert(1)</link>
      <description>Should be skipped.</description>
    </item></channel></rss>
    """
    source = Source(name="Test", url="https://example.com/feed", limit=5)

    assert parse_feed(rss, source, lookback_days=7) == []
