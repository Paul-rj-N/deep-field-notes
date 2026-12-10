"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from deep_field_notes import create_app
from deep_field_notes.models import db


@pytest.fixture()
def app(tmp_path: Path):
    database = tmp_path / "test.sqlite"
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database.as_posix()}",
            "OUTBOX_DIR": str(tmp_path / "outbox"),
            "MAIL_DRY_RUN": True,
        }
    )
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def runner(app):
    return app.test_cli_runner()
