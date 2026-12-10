"""Editorial relevance filters applied before stories reach the review screen.

The feeds mix real space news with movie trailers, game streams, shopping
guides, and evergreen utility pages. Those are noise in a weekly news digest,
so they are dropped early rather than left for the editor to weed out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

OFF_TOPIC_KEYWORDS: tuple[str, ...] = (
    "trailer",
    "teaser",
    "box office",
    "netflix",
    "hulu",
    "disney+",
    "video game",
    "playstation",
    "xbox",
    "nintendo",
    "esports",
    "celebrity",
    "cosplay",
    "horoscope",
    "tarot",
    "crossword",
    "giveaway",
    "sweepstakes",
    "coupon",
    "deal of the day",
    "black friday",
    "cyber monday",
    "how to watch",
    "watch live",
    "live stream",
    "pleaded guilty",
    "sentenced to",
    "arrested",
    "handcuffs",
    "theft",
    "lawsuit",
    "sued",
    "rainfall",
    "soaks",
    "flooding",
    "wildfire",
    "heat wave",
    "drought",
    "agriculture",
    "landsat",
    "water management",
    "aeronautics",
    "jet engine",
    "aircraft engine",
    "hybrid-electric",
)

# These words are suspicious in a headline or URL but can be legitimate in body
# text ("thin-film solar array", "gaming GPU used for a simulation").
TITLE_ONLY_KEYWORDS: tuple[str, ...] = (
    "movie",
    "film",
    "cinema",
    "actor",
    "actress",
    "gaming",
    "gameplay",
    "quiz",
    "discount",
    "t-shirt",
    "poster",
    "review:",
)

EVERGREEN_KEYWORDS: tuple[str, ...] = (
    "full moon calendar",
    "moon calendar",
    "moon phases",
    "the sky today",
    "sky this week",
    "this week's sky",
    "night sky this week",
    "what's in the sky",
    "stargazing guide",
    "star chart",
    "visible planets",
    "planet parade",
    "tonight's sky",
    "picture of the day",
    "photo of the day",
    "image of the day",
    "astronomy picture",
    "today in the history",
    "this day in history",
    "on this day",
    "best telescopes",
    "best binoculars",
    "gift guide",
    "buying guide",
)

OFF_TOPIC_URL_PARTS: tuple[str, ...] = (
    "/entertainment/",
    "/space-games/",
    "/space-movies-shows/",
    "/deals/",
    "/coupons/",
    "/gift-guides/",
    "/reviews/",
    "/picture-of-the-day/",
    "/photo-of-the-day/",
    "/how-to-watch",
    "/today-in-the-history",
)

# "Dec. 3, 1973: Pioneer 10's jovian flyby" is a history column, not news.
_HISTORY_TITLE = re.compile(
    r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+\d{1,2},\s+\d{4}:",
    re.IGNORECASE,
)


def _phrase_pattern(phrases: tuple[str, ...]) -> re.Pattern[str]:
    ordered = sorted({phrase.strip() for phrase in phrases if phrase.strip()}, key=len, reverse=True)
    return re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(phrase) for phrase in ordered) + r")(?!\w)",
        re.IGNORECASE,
    )


_DEFAULT_PATTERN = _phrase_pattern(OFF_TOPIC_KEYWORDS + EVERGREEN_KEYWORDS)
_TITLE_PATTERN = _phrase_pattern(TITLE_ONLY_KEYWORDS)


@lru_cache(maxsize=32)
def _extra_pattern(keywords: tuple[str, ...]) -> re.Pattern[str] | None:
    if not keywords:
        return None
    return _phrase_pattern(keywords)


@dataclass(frozen=True)
class StoryFilter:
    """Drop off-topic and evergreen stories before they reach the editor.

    Built-in rules always apply. A deployment can add its own keywords and URL
    fragments from ``config.yaml``.
    """

    extra_keywords: tuple[str, ...] = ()
    extra_url_parts: tuple[str, ...] = ()

    def allows(self, title: str, summary: str, url: str) -> bool:
        if _HISTORY_TITLE.search((title or "").strip()):
            return False

        haystack = f"{title or ''} {summary or ''}"[:1500]
        if _DEFAULT_PATTERN.search(haystack):
            return False

        title_and_url = f"{title or ''} {url or ''}"
        if _TITLE_PATTERN.search(title_and_url):
            return False

        extra = _extra_pattern(self.extra_keywords)
        if extra is not None and extra.search(haystack):
            return False

        lowered_url = (url or "").lower()
        if any(part in lowered_url for part in OFF_TOPIC_URL_PARTS):
            return False
        if any(part.lower() in lowered_url for part in self.extra_url_parts):
            return False
        return True
