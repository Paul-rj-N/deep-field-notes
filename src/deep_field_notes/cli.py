"""Flask CLI commands."""

from __future__ import annotations

import click
from flask import current_app
from flask.cli import with_appcontext

from .demo import seed_demo
from .models import db


@click.command("init-db")
@with_appcontext
def init_db_command() -> None:
    """Create the SQLite tables."""
    db.create_all()
    click.echo("Database initialised.")


@click.command("seed-demo")
@with_appcontext
def seed_demo_command() -> None:
    """Create a demo edition and demo subscribers."""
    config = current_app.config["APP_CONFIG"]
    edition = seed_demo(config)
    click.echo(f"Created demo edition #{edition.id}: {edition.title}")


def register_cli(app) -> None:
    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_demo_command)
