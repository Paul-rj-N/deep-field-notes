"""Render the newsletter email and deliver it (or write dry-run .eml files)."""

from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from types import SimpleNamespace
from typing import Sequence

from flask import current_app, render_template

from .config import AppConfig
from .constants import (
    SEND_DRY_RUN,
    SEND_FAILED,
    SEND_SENT,
    STATUS_APPROVED,
    STATUS_SENT,
)
from .models import Edition, Send, Subscriber, db, utcnow
from .services import format_long_date

logger = logging.getLogger(__name__)


class MailConfigError(RuntimeError):
    """Raised when SMTP settings are incomplete."""


class SendError(RuntimeError):
    """Raised when an edition cannot be sent."""


@dataclass(frozen=True)
class MailSettings:
    host: str
    port: int
    security: str
    username: str | None
    password: str | None
    from_addr: str


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str
    unsubscribe_url: str


@dataclass
class SendOutcome:
    subscriber: str
    status: str
    error: str | None = None


@dataclass
class SendReport:
    dry_run: bool
    outcomes: list[SendOutcome] = field(default_factory=list)
    preview_path: Path | None = None

    @property
    def sent_count(self) -> int:
        return sum(1 for item in self.outcomes if item.status in {SEND_SENT, SEND_DRY_RUN})

    @property
    def failed_count(self) -> int:
        return sum(1 for item in self.outcomes if item.status == SEND_FAILED)

    @property
    def ok(self) -> bool:
        return self.failed_count == 0


def load_mail_settings(app) -> MailSettings:
    host = (app.config.get("MAIL_HOST") or "").strip()
    from_addr = (app.config.get("MAIL_FROM") or "").strip()
    missing = [name for name, value in (("SMTP_HOST", host), ("EMAIL_FROM", from_addr)) if not value]
    if missing:
        raise MailConfigError(
            "Missing " + ", ".join(missing) + ". Add them to .env or use a dry run."
        )

    security = (app.config.get("MAIL_SECURITY") or "starttls").strip().lower()
    if security not in {"starttls", "ssl", "none"}:
        raise MailConfigError("SMTP_SECURITY must be one of: starttls, ssl, none.")

    default_port = 465 if security == "ssl" else 587
    try:
        port = int(app.config.get("MAIL_PORT") or default_port)
    except (TypeError, ValueError) as exc:
        raise MailConfigError("SMTP_PORT must be a number.") from exc

    return MailSettings(
        host=host,
        port=port,
        security=security,
        username=(app.config.get("MAIL_USER") or "").strip() or None,
        password=app.config.get("MAIL_PASSWORD") or None,
        from_addr=from_addr,
    )


def _date_label(edition: Edition) -> str:
    created = edition.created_at or datetime.now(timezone.utc)
    return format_long_date(created)


def render_email(
    config: AppConfig,
    edition: Edition,
    subscriber: Subscriber | SimpleNamespace | None = None,
) -> RenderedEmail:
    base_url = config.base_url
    if subscriber is not None:
        unsubscribe_url = f"{base_url}/unsubscribe/{subscriber.token}"
    else:
        unsubscribe_url = f"{base_url}/unsubscribe/preview"
        subscriber = SimpleNamespace(name="", email="preview@example.com", token="preview")

    context = {
        "config": config,
        "edition": edition,
        "sections": edition.sections(),
        "subscriber": subscriber,
        "unsubscribe_url": unsubscribe_url,
        "preheader": config.tagline,
        "date_label": _date_label(edition),
        "story_count": edition.selected_count,
    }
    html = render_template("emails/newsletter.html", **context)
    text = render_template("emails/newsletter.txt", **context)
    return RenderedEmail(
        subject=edition.title,
        html=html,
        text=text,
        unsubscribe_url=unsubscribe_url,
    )


def build_message(
    rendered: RenderedEmail,
    *,
    from_addr: str,
    to_addr: str,
    from_name: str = "Deep Field Notes",
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = rendered.subject
    message["From"] = formataddr((from_name, from_addr))
    message["To"] = to_addr
    message["List-Unsubscribe"] = f"<{rendered.unsubscribe_url}>"
    message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(rendered.text)
    message.add_alternative(rendered.html, subtype="html")
    return message


def send_message(settings: MailSettings, message: EmailMessage, *, timeout: int = 30) -> None:
    if settings.security == "ssl":
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
    else:
        client = smtplib.SMTP(settings.host, settings.port, timeout=timeout)

    try:
        client.ehlo()
        if settings.security == "starttls":
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
        if settings.username:
            client.login(settings.username, settings.password or "")
        client.send_message(message)
    finally:
        try:
            client.quit()
        except Exception:  # pragma: no cover - best effort cleanup
            client.close()


def _outbox_dir(edition_id: int) -> Path:
    base = current_app.config.get("OUTBOX_DIR") or (
        Path(current_app.instance_path) / "outbox"
    )
    path = Path(base) / f"edition-{edition_id}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_filename(email: str) -> str:
    return email.replace("@", "_at_").replace("/", "_")


def _write_eml(path: Path, message: EmailMessage) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(message.as_bytes())
    return path


def _active_subscribers() -> list[Subscriber]:
    return (
        Subscriber.query.filter_by(active=True)
        .order_by(Subscriber.id)
        .all()
    )


def send_test(
    app,
    config: AppConfig,
    edition: Edition,
    to_email: str,
    *,
    dry_run: bool,
) -> Path | None:
    rendered = render_email(config, edition)
    if dry_run:
        message = build_message(
            rendered,
            from_addr=(app.config.get("MAIL_FROM") or "preview@example.com"),
            to_addr=to_email,
            from_name=config.name,
        )
        path = _outbox_dir(edition.id) / f"test-{_safe_filename(to_email)}.eml"
        return _write_eml(path, message)

    settings = load_mail_settings(app)
    message = build_message(
        rendered,
        from_addr=settings.from_addr,
        to_addr=to_email,
        from_name=config.name,
    )
    send_message(settings, message)
    return None


def send_edition(
    app,
    config: AppConfig,
    edition: Edition,
    *,
    dry_run: bool,
) -> SendReport:
    if edition.selected_count == 0:
        raise SendError("Select at least one story before sending.")
    if edition.status == STATUS_SENT:
        raise SendError("This edition has already been sent.")
    if edition.status != STATUS_APPROVED:
        raise SendError("Approve the edition before sending.")

    subscribers = _active_subscribers()
    if not subscribers and not dry_run:
        raise SendError("There are no active subscribers to send to.")

    if dry_run:
        return _dry_run(config, edition, subscribers)

    settings = load_mail_settings(app)
    report = SendReport(dry_run=False)

    for subscriber in subscribers:
        already_sent = (
            Send.query.filter_by(
                edition_id=edition.id,
                subscriber_id=subscriber.id,
                dry_run=False,
                status=SEND_SENT,
            ).first()
            is not None
        )
        if already_sent:
            continue

        rendered = render_email(config, edition, subscriber)
        message = build_message(
            rendered,
            from_addr=settings.from_addr,
            to_addr=subscriber.email,
            from_name=config.name,
        )
        try:
            send_message(settings, message)
        except Exception as exc:  # noqa: BLE001 - report per-recipient failure
            logger.exception("Send failed for %s", subscriber.email)
            db.session.add(
                Send(
                    edition_id=edition.id,
                    subscriber_id=subscriber.id,
                    status=SEND_FAILED,
                    dry_run=False,
                    error=str(exc)[:1000],
                )
            )
            report.outcomes.append(SendOutcome(subscriber.email, SEND_FAILED, str(exc)))
        else:
            db.session.add(
                Send(
                    edition_id=edition.id,
                    subscriber_id=subscriber.id,
                    status=SEND_SENT,
                    dry_run=False,
                )
            )
            report.outcomes.append(SendOutcome(subscriber.email, SEND_SENT))
        db.session.commit()

    active_ids = {subscriber.id for subscriber in subscribers}
    sent_ids = {
        row.subscriber_id
        for row in Send.query.filter_by(
            edition_id=edition.id, dry_run=False, status=SEND_SENT
        ).all()
    }
    if active_ids and active_ids <= sent_ids:
        edition.status = STATUS_SENT
        edition.sent_at = utcnow()
        db.session.commit()

    return report


def _dry_run(
    config: AppConfig,
    edition: Edition,
    subscribers: Sequence[Subscriber],
) -> SendReport:
    Send.query.filter_by(edition_id=edition.id, dry_run=True).delete()
    db.session.commit()

    report = SendReport(dry_run=True)
    if not subscribers:
        rendered = render_email(config, edition)
        message = build_message(
            rendered,
            from_addr="preview@example.com",
            to_addr="preview@example.com",
            from_name=config.name,
        )
        report.preview_path = _write_eml(
            _outbox_dir(edition.id) / "preview.eml", message
        )
        return report

    for subscriber in subscribers:
        rendered = render_email(config, edition, subscriber)
        message = build_message(
            rendered,
            from_addr="preview@example.com",
            to_addr=subscriber.email,
            from_name=config.name,
        )
        _write_eml(
            _outbox_dir(edition.id) / f"{_safe_filename(subscriber.email)}.eml",
            message,
        )
        db.session.add(
            Send(
                edition_id=edition.id,
                subscriber_id=subscriber.id,
                status=SEND_DRY_RUN,
                dry_run=True,
            )
        )
        report.outcomes.append(SendOutcome(subscriber.email, SEND_DRY_RUN))

    db.session.commit()
    return report
