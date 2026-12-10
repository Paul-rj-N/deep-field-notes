"""Subscriber management and CSV import."""

from __future__ import annotations

import csv
import io

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..models import Subscriber, db, utcnow
from ..validation import is_valid_email, normalize_email

bp = Blueprint("subscribers", __name__, url_prefix="/subscribers")


def _parse_csv(content: str) -> list[tuple[str, str]]:
    rows = list(csv.reader(io.StringIO(content)))
    if not rows:
        return []

    header = [cell.strip().lower() for cell in rows[0]]
    if "email" in header:
        email_index = header.index("email")
        name_index = header.index("name") if "name" in header else None
        start = 1
    else:
        email_index = 0
        name_index = 1 if len(header) > 1 else None
        start = 0

    parsed: list[tuple[str, str]] = []
    for row in rows[start:]:
        if len(row) <= email_index:
            continue
        email = normalize_email(row[email_index])
        name = ""
        if name_index is not None and len(row) > name_index:
            name = row[name_index].strip()
        if email:
            parsed.append((email, name))
    return parsed


@bp.get("/")
def index():
    subscribers = Subscriber.query.order_by(Subscriber.created_at.desc()).all()
    return render_template("subscribers.html", subscribers=subscribers)


@bp.post("/")
def add():
    email = normalize_email(request.form.get("email"))
    name = (request.form.get("name") or "").strip()

    if not is_valid_email(email):
        flash("Enter a valid email address.", "error")
        return redirect(url_for("subscribers.index"))

    existing = Subscriber.query.filter_by(email=email).first()
    if existing is not None:
        existing.name = name or existing.name
        existing.active = True
        existing.unsubscribed_at = None
        db.session.commit()
        flash(f"{email} is on the list again.", "success")
        return redirect(url_for("subscribers.index"))

    db.session.add(Subscriber(email=email, name=name))
    db.session.commit()
    flash(f"Added {email}.", "success")
    return redirect(url_for("subscribers.index"))


@bp.post("/import")
def import_csv():
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        flash("Choose a CSV file to import.", "error")
        return redirect(url_for("subscribers.index"))

    try:
        content = upload.read().decode("utf-8-sig", errors="replace")
        rows = _parse_csv(content)
    except Exception as exc:  # noqa: BLE001 - show parse errors in the UI
        flash(f"Could not read that CSV: {exc}", "error")
        return redirect(url_for("subscribers.index"))

    added = 0
    skipped = 0
    invalid = 0
    for email, name in rows:
        if not is_valid_email(email):
            invalid += 1
            continue
        if Subscriber.query.filter_by(email=email).first() is not None:
            skipped += 1
            continue
        db.session.add(Subscriber(email=email, name=name))
        added += 1
    db.session.commit()

    flash(
        f"Imported {added}; skipped {skipped} existing; ignored {invalid} invalid.",
        "success" if added else "info",
    )
    return redirect(url_for("subscribers.index"))


@bp.post("/<int:subscriber_id>/toggle")
def toggle(subscriber_id: int):
    subscriber = db.get_or_404(Subscriber, subscriber_id)
    if subscriber.active:
        subscriber.active = False
        subscriber.unsubscribed_at = utcnow()
    else:
        subscriber.active = True
        subscriber.unsubscribed_at = None
    db.session.commit()
    state = "active" if subscriber.active else "unsubscribed"
    flash(f"{subscriber.email} is now {state}.", "info")
    return redirect(url_for("subscribers.index"))
