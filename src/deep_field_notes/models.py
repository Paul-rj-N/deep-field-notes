"""Database models for editions, articles, subscribers, and sends."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from urllib.parse import urlsplit

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint

from .constants import (
    STATUS_DRAFT,
    STATUS_SENT,
    TOPIC_LABELS,
    TOPIC_ORDER,
)

db = SQLAlchemy()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_token() -> str:
    return secrets.token_urlsafe(24)


class Edition(db.Model):
    __tablename__ = "editions"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=STATUS_DRAFT)
    is_demo = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    approved_at = db.Column(db.DateTime(timezone=True))
    sent_at = db.Column(db.DateTime(timezone=True))

    hero_image_url = db.Column(db.Text)
    hero_title = db.Column(db.String(300))
    hero_link = db.Column(db.Text)
    hero_credit = db.Column(db.String(300))
    hero_explanation = db.Column(db.Text)

    articles = db.relationship(
        "Article",
        back_populates="edition",
        cascade="all, delete-orphan",
        order_by="Article.position",
    )
    sends = db.relationship(
        "Send",
        back_populates="edition",
        cascade="all, delete-orphan",
        order_by="Send.id",
    )

    @property
    def selected_articles(self) -> list["Article"]:
        return [article for article in self.articles if article.selected]

    @property
    def selected_count(self) -> int:
        return sum(1 for article in self.articles if article.selected)

    @property
    def candidate_articles(self) -> list["Article"]:
        return [article for article in self.articles if not article.selected]

    @property
    def can_edit(self) -> bool:
        return self.status != STATUS_SENT

    @property
    def can_send(self) -> bool:
        return self.status != STATUS_SENT and self.selected_count > 0

    @property
    def validation_issues(self) -> list[str]:
        """Editorial checks that must pass before approval."""
        issues: list[str] = []
        if self.selected_count == 0:
            issues.append("Select at least one story.")
            return issues

        for article in self.selected_articles:
            label = (article.title or "Untitled story").strip()
            if len(label) > 70:
                label = label[:67].rstrip() + "..."
            if not (article.title or "").strip():
                issues.append("A selected story has no headline.")
            if not (article.summary or "").strip():
                issues.append(f'"{label}" needs a summary.')
            if not (article.why_it_matters or "").strip():
                issues.append(f'"{label}" needs a why-it-matters line.')
        return issues

    def sections(self) -> list[tuple[str, str, list["Article"]]]:
        """Selected articles grouped by topic, in display order."""
        grouped: dict[str, list[Article]] = {}
        for article in self.selected_articles:
            grouped.setdefault(article.topic, []).append(article)
        sections: list[tuple[str, str, list[Article]]] = []
        for slug in sorted(grouped, key=lambda value: TOPIC_ORDER.get(value, 99)):
            sections.append(
                (slug, TOPIC_LABELS.get(slug, slug.title()), grouped[slug])
            )
        return sections

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Edition {self.id} {self.title!r} {self.status}>"


class Article(db.Model):
    __tablename__ = "articles"
    __table_args__ = (
        UniqueConstraint("edition_id", "url", name="uq_articles_edition_url"),
    )

    id = db.Column(db.Integer, primary_key=True)
    edition_id = db.Column(
        db.Integer, db.ForeignKey("editions.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(400), nullable=False)
    url = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(120), nullable=False)
    topic = db.Column(db.String(40), nullable=False, default="astrophysics")
    summary = db.Column(db.Text, nullable=False, default="")
    why_it_matters = db.Column(db.Text, nullable=False, default="")
    published_at = db.Column(db.DateTime(timezone=True))
    image_url = db.Column(db.Text)
    selected = db.Column(db.Boolean, nullable=False, default=False)
    position = db.Column(db.Integer, nullable=False, default=0)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    edition = db.relationship("Edition", back_populates="articles")

    @property
    def topic_label(self) -> str:
        return TOPIC_LABELS.get(self.topic, self.topic.title())

    @property
    def host(self) -> str:
        try:
            return urlsplit(self.url).netloc.removeprefix("www.")
        except ValueError:
            return ""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Article {self.id} {self.title!r}>"


class Subscriber(db.Model):
    __tablename__ = "subscribers"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(320), nullable=False, unique=True)
    name = db.Column(db.String(160), nullable=False, default="")
    token = db.Column(db.String(64), nullable=False, unique=True, default=new_token)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    unsubscribed_at = db.Column(db.DateTime(timezone=True))

    sends = db.relationship("Send", back_populates="subscriber")

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Subscriber {self.email!r} active={self.active}>"


class Send(db.Model):
    __tablename__ = "sends"

    id = db.Column(db.Integer, primary_key=True)
    edition_id = db.Column(
        db.Integer, db.ForeignKey("editions.id", ondelete="CASCADE"), nullable=False
    )
    subscriber_id = db.Column(
        db.Integer, db.ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(db.String(20), nullable=False)
    dry_run = db.Column(db.Boolean, nullable=False, default=False)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    error = db.Column(db.Text)

    edition = db.relationship("Edition", back_populates="sends")
    subscriber = db.relationship("Subscriber", back_populates="sends")
