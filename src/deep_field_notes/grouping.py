"""Group articles by topic for templates."""

from __future__ import annotations

from .constants import TOPICS


def group_by_topic(articles) -> list[tuple[str, str, list]]:
    """Return ``[(slug, label, articles), ...]`` in display order."""
    groups: list[tuple[str, str, list]] = []
    known = {slug for slug, _label in TOPICS}
    for slug, label in TOPICS:
        items = sorted(
            (article for article in articles if article.topic == slug),
            key=lambda article: article.position,
        )
        if items:
            groups.append((slug, label, items))

    leftovers = sorted(
        (article for article in articles if article.topic not in known),
        key=lambda article: article.position,
    )
    if leftovers:
        groups.append(("other", "More Stories", leftovers))
    return groups
