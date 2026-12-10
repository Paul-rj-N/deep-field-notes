"""Deep Field Notes application factory."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, current_app, render_template

from .config import load_app_config
from .constants import STATUS_LABELS, TOPICS
from .glossary import glossify_email, glossify_text, glossify_web
from .grouping import group_by_topic
from .models import db


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def create_app(test_config: dict | None = None) -> Flask:
    project_root = Path(__file__).resolve().parents[2]
    load_dotenv(project_root / ".env")
    load_dotenv()

    app = Flask(
        __name__,
        instance_relative_config=True,
        instance_path=str(project_root / "instance"),
    )
    database_path = Path(app.instance_path) / "deep_field_notes.sqlite"
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{database_path.as_posix()}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        CONFIG_PATH=os.environ.get("DFN_CONFIG", str(project_root / "config.yaml")),
        BASE_URL=os.environ.get("BASE_URL", ""),
        OUTBOX_DIR=os.environ.get("OUTBOX_DIR", str(Path(app.instance_path) / "outbox")),
        MAIL_HOST=os.environ.get("SMTP_HOST", ""),
        MAIL_PORT=os.environ.get("SMTP_PORT", "587"),
        MAIL_SECURITY=os.environ.get("SMTP_SECURITY", "starttls"),
        MAIL_USER=os.environ.get("SMTP_USER", ""),
        MAIL_PASSWORD=os.environ.get("SMTP_PASSWORD", ""),
        MAIL_FROM=os.environ.get("EMAIL_FROM", ""),
        MAIL_DRY_RUN=_as_bool(os.environ.get("MAIL_DRY_RUN"), default=True),
    )

    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    from . import models  # noqa: F401 - registers models before create_all

    with app.app_context():
        db.create_all()

    app_config = app.config.get("APP_CONFIG")
    if app_config is None:
        app_config = load_app_config(app.config["CONFIG_PATH"])
    if app.config.get("BASE_URL"):
        app_config = replace(app_config, base_url=app.config["BASE_URL"].rstrip("/"))
    app.config["APP_CONFIG"] = app_config

    app.jinja_env.filters["glossify"] = glossify_web
    app.jinja_env.filters["glossify_email"] = glossify_email
    app.jinja_env.filters["glossify_text"] = glossify_text
    app.jinja_env.filters["datefmt"] = _format_date
    app.jinja_env.globals["group_by_topic"] = group_by_topic

    @app.context_processor
    def inject_globals() -> dict:
        return {
            "app_config": current_app.config["APP_CONFIG"],
            "status_labels": STATUS_LABELS,
            "topics": TOPICS,
            "mail_dry_run": bool(current_app.config.get("MAIL_DRY_RUN", True)),
            "current_year": datetime.now(timezone.utc).year,
        }

    from .views import articles, editions, main, subscribers

    app.register_blueprint(main.bp)
    app.register_blueprint(editions.bp)
    app.register_blueprint(articles.bp)
    app.register_blueprint(subscribers.bp)

    from .cli import register_cli

    register_cli(app)

    @app.errorhandler(404)
    def not_found(error):  # pragma: no cover - template path
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def server_error(error):  # pragma: no cover - template path
        db.session.rollback()
        return render_template("500.html"), 500

    return app


def _format_date(value, fmt: str = "%b %d, %Y") -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone()
    try:
        return value.strftime(fmt)
    except AttributeError:
        return str(value)
