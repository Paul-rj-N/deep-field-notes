"""Dashboard, settings, demo seeding, and unsubscribe."""

from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from ..constants import STATUS_APPROVED, STATUS_DRAFT, STATUS_SENT
from ..demo import seed_demo
from ..glossary import GLOSSARY
from ..models import Edition, Subscriber, db, utcnow

bp = Blueprint("main", __name__)


@bp.get("/")
def dashboard():
    editions = Edition.query.order_by(Edition.created_at.desc()).limit(6).all()
    stats = {
        "editions": Edition.query.count(),
        "drafts": Edition.query.filter_by(status=STATUS_DRAFT).count(),
        "approved": Edition.query.filter_by(status=STATUS_APPROVED).count(),
        "sent": Edition.query.filter_by(status=STATUS_SENT).count(),
        "subscribers": Subscriber.query.filter_by(active=True).count(),
    }
    return render_template(
        "dashboard.html",
        editions=editions,
        stats=stats,
        has_demo=Edition.query.filter_by(is_demo=True).first() is not None,
    )


@bp.get("/settings")
def settings():
    config = current_app.config["APP_CONFIG"]
    mail_host = (current_app.config.get("MAIL_HOST") or "").strip()
    mail_from = (current_app.config.get("MAIL_FROM") or "").strip()
    return render_template(
        "settings.html",
        config=config,
        mail_host=mail_host,
        mail_from=mail_from,
        mail_configured=bool(mail_host and mail_from),
        dry_run=bool(current_app.config.get("MAIL_DRY_RUN", True)),
        glossary_count=len(GLOSSARY),
    )


@bp.post("/demo/seed")
def demo_seed():
    config = current_app.config["APP_CONFIG"]
    edition = seed_demo(config)
    flash(
        f"Demo edition #{edition.id} created with {len(edition.articles)} stories.",
        "success",
    )
    return redirect(url_for("editions.detail", edition_id=edition.id))


@bp.get("/healthz")
def healthz():
    return {"status": "ok"}


@bp.get("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="favicon.svg"))


@bp.route("/unsubscribe/<token>", methods=["GET", "POST"])
def unsubscribe(token: str):
    if token == "preview":
        return render_template("unsubscribe.html", subscriber=None, state="preview")

    subscriber = Subscriber.query.filter_by(token=token).first()
    if subscriber is None:
        return render_template("unsubscribe.html", subscriber=None, state="unknown"), 404

    if request.method == "POST":
        if subscriber.active:
            subscriber.active = False
            subscriber.unsubscribed_at = utcnow()
            db.session.commit()
        return render_template("unsubscribe.html", subscriber=subscriber, state="done")

    state = "already" if not subscriber.active else "confirm"
    return render_template("unsubscribe.html", subscriber=subscriber, state=state)
