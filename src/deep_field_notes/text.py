"""Text cleanup shared by the fetcher, classifier, and summarizer.

Feeds are messy: they append "Continue reading" links, "The post ... appeared
first on ..." credits, truncated snippets, and stray quotes. Cleaning once, in
one place, keeps summaries and topic scores honest.
"""

from __future__ import annotations

import re

_QUOTE_CHARS = "\"'“”‘’«»"

# Snippets that mark the end of the useful article text. Anything after one of
# these is site chrome, not story.
_BOILERPLATE_CUT = re.compile(
    r"\s*(?:"
    r"Continue reading"
    r"|Read more"
    r"|Read the full story"
    r"|The post\b.{0,300}?\bappeared first on\b.{0,120}"
    r"|This (?:article|story)\b.{0,120}?\bappeared first on\b.{0,120}"
    r")",
    re.IGNORECASE | re.DOTALL,
)

# Some feeds concatenate the link text without a space ("back toContinue").
_MISSING_SPACE = re.compile(
    r"(?<=[a-z0-9\)])(?=(?:Continue reading|Read more|The post)\b)",
    re.IGNORECASE,
)

# NASA wraps articles in site chrome: a reading-time label, a section banner,
# a photo credit, and a navigation block that repeats every Earth-science page.
_NASA_PREFIX = re.compile(r"^\s*\d+\s*min read\s*", re.IGNORECASE)
_NASA_BANNER = re.compile(
    r"\s*Preparations for Next Moonwalk Simulations Underway \(and Underwater\)\s*",
    re.IGNORECASE,
)
_NASA_PHOTO_CREDIT = re.compile(
    r"^\s*Photo of .{0,160}? Credit: .{0,80}?\s+", re.IGNORECASE
)
_NASA_NAV = re.compile(
    r"\bEarth Explore Explore Earth Science\b.{0,1200}?\bAbout Us\b\s*",
    re.IGNORECASE | re.DOTALL,
)
_NASA_FOOTER = re.compile(
    r"\s*(?:Original Video and Assets|Share Details|Last Updated|Related Terms|"
    r"Explore More|Keep Exploring|Earth Videos Collection)\b.{0,1200}$",
    re.IGNORECASE | re.DOTALL,
)

_NULLISH = frozenset({"null", "none", "undefined", "n/a", "na"})

# Truncation markers such as "[…]", "[...]", or a trailing ellipsis.
_TRUNCATION = re.compile(
    r"\s*(?:\[\s*(?:…|\.{3})\s*\]|\(\s*(?:…|\.{3})\s*\)|…+|\.{3,})\s*$"
)

# Whole sentences that are metadata rather than story.
_METADATA_SENTENCE = re.compile(
    r"^(?:"
    r"Written by\b"
    r"|By\b.{0,80}\b(?:Reuters|AP|AFP|Staff|Press)\b"
    r"|Image credit:"
    r"|Credit:"
    r"|Caption:"
    r"|Advertisement\b"
    r"|Sign up\b"
    r"|Subscribe\b"
    r"|Follow us\b"
    r"|Read more\b"
    r"|Earth planning date:"
    r"|This post\b"
    r"|The post\b"
    r")",
    re.IGNORECASE,
)

_TERMINAL_PUNCTUATION = re.compile(r"[.!?][\"'”’)]?\s*$")

_STOPWORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be because
    been before being below between both but by can could did do does doing down
    during each few for from further had has have having he her here hers herself
    him himself his how i if in into is it its itself just me more most my myself
    no nor not now of off on once only or other our ours ourselves out over own
    same she should so some such than that the their theirs them themselves then
    there these they this those through to too under until up very was we were
    what when where which while who whom why will with would you your yours
    yourself yourselves said says say one two new may might must us get got make
    made many much per via
    """.split()
)


def drop_unbalanced_trailing_quote(text: str) -> str:
    """Remove a lone closing quote left behind by a truncated feed snippet."""
    cleaned = text.rstrip()
    if cleaned.endswith('"') and cleaned.count('"') % 2 == 1:
        return cleaned[:-1].rstrip()
    if cleaned.endswith("”") and cleaned.count("“") != cleaned.count("”"):
        return cleaned[:-1].rstrip()
    if cleaned.endswith("’") and cleaned.count("‘") > cleaned.count("’"):
        return cleaned[:-1].rstrip()
    return cleaned


def clean_text(text: str | None) -> str:
    """Return feed text without site chrome, truncation markers, or bad spacing."""
    if not text:
        return ""

    cleaned = _MISSING_SPACE.sub(" ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    cleaned = _NASA_PREFIX.sub("", cleaned)
    cleaned = _NASA_BANNER.sub(" ", cleaned)
    cleaned = _NASA_PHOTO_CREDIT.sub("", cleaned)
    cleaned = _NASA_NAV.sub(" ", cleaned)
    cleaned = _NASA_FOOTER.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if cleaned.lower() in _NULLISH:
        return ""

    match = _BOILERPLATE_CUT.search(cleaned)
    if match:
        cleaned = cleaned[: match.start()].strip()

    for _ in range(3):
        without_marker = _TRUNCATION.sub("", cleaned).strip()
        if without_marker == cleaned:
            break
        cleaned = without_marker

    # A feed that cuts off inside a parenthetical leaves "(all" behind.
    cleaned = re.sub(r"\s*\([^)]*$", "", cleaned).strip()

    cleaned = drop_unbalanced_trailing_quote(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def is_metadata_sentence(sentence: str) -> bool:
    return bool(_METADATA_SENTENCE.search((sentence or "").strip()))


def ends_sentence(text: str) -> bool:
    return bool(_TERMINAL_PUNCTUATION.search((text or "").strip()))


def is_quote_only(text: str) -> bool:
    """True when a snippet is just one quoted line, not a readable summary."""
    stripped = (text or "").strip()
    if len(stripped) < 2:
        return False
    if stripped[0] not in _QUOTE_CHARS or stripped[-1] not in _QUOTE_CHARS:
        return False
    inner = stripped[1:-1].strip()
    if not inner:
        return True
    return len(re.findall(r"[.!?][\"'”’]?(?:\s|$)", inner)) <= 1


def normalize_title(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


def title_tokens(text: str) -> set[str]:
    return {
        word
        for word in normalize_title(text).split()
        if len(word) > 2 and word not in _STOPWORDS
    }


def similar_titles(left: set[str], right: set[str]) -> float:
    """Jaccard similarity between two title token sets."""
    if len(left) < 4 or len(right) < 4:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)
