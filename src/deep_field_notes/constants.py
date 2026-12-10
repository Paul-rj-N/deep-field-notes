"""Shared constants for topics and edition statuses."""

from __future__ import annotations

TOPICS: tuple[tuple[str, str], ...] = (
    ("spaceflight", "Spaceflight & Missions"),
    ("astronomy", "Astronomy & Skywatching"),
    ("astrophysics", "Astrophysics & Discoveries"),
)

TOPIC_LABELS: dict[str, str] = dict(TOPICS)
TOPIC_SLUGS: tuple[str, ...] = tuple(slug for slug, _ in TOPICS)
TOPIC_ORDER: dict[str, int] = {slug: index for index, slug in enumerate(TOPIC_SLUGS)}

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_SENT = "sent"

STATUS_LABELS: dict[str, str] = {
    STATUS_DRAFT: "Draft",
    STATUS_APPROVED: "Approved",
    STATUS_SENT: "Sent",
}

SEND_SENT = "sent"
SEND_FAILED = "failed"
SEND_DRY_RUN = "dry_run"
