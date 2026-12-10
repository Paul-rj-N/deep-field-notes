"""Story editing, selection, and ordering."""

from __future__ import annotations

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from ..constants import TOPIC_LABELS
from ..models import Article, db

bp = Blueprint("articles", __name__, url_prefix="/articles")


@bp.get("/<int:article_id>/edit")
def edit(article_id: int):
    article = db.get_or_404(Article, article_id)
    return render_template(
        "article_edit.html",
        article=article,
        edition=article.edition,
    )


@bp.post("/<int:article_id>")
def update(article_id: int):
    article = db.get_or_404(Article, article_id)
    edition = article.edition

    if not edition.can_edit:
        flash("Sent editions are locked.", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    title = (request.form.get("title") or "").strip()
    if not title:
        flash("A story needs a title.", "error")
        return redirect(url_for("articles.edit", article_id=article.id))

    article.title = title
    article.summary = (request.form.get("summary") or "").strip()
    article.why_it_matters = (request.form.get("why_it_matters") or "").strip()

    topic = (request.form.get("topic") or "").strip()
    if topic in TOPIC_LABELS:
        article.topic = topic

    article.selected = request.form.get("selected") == "on"
    db.session.commit()
    flash("Story updated.", "success")
    return redirect(url_for("editions.detail", edition_id=edition.id))


def _article_lists(edition):
    return render_template("partials/article_lists.html", edition=edition)


@bp.post("/<int:article_id>/toggle")
def toggle(article_id: int):
    article = db.get_or_404(Article, article_id)
    edition = article.edition

    if not edition.can_edit:
        return "This edition is locked.", 409

    article.selected = not article.selected
    db.session.commit()

    if request.headers.get("HX-Request"):
        return _article_lists(edition)
    return redirect(url_for("editions.detail", edition_id=edition.id))


@bp.post("/<int:article_id>/move")
def move(article_id: int):
    article = db.get_or_404(Article, article_id)
    edition = article.edition
    direction = (request.form.get("direction") or "").strip().lower()

    if not edition.can_edit:
        return "This edition is locked.", 409
    if direction not in {"up", "down"} or not article.selected:
        return _article_lists(edition)

    siblings = [
        sibling
        for sibling in edition.selected_articles
        if sibling.topic == article.topic
    ]
    siblings.sort(key=lambda sibling: sibling.position)
    if article not in siblings:
        return _article_lists(edition)

    index = siblings.index(article)
    swap_index = index - 1 if direction == "up" else index + 1
    if 0 <= swap_index < len(siblings):
        other = siblings[swap_index]
        article.position, other.position = other.position, article.position
        db.session.commit()

    if request.headers.get("HX-Request"):
        return _article_lists(edition)
    return redirect(url_for("editions.detail", edition_id=edition.id))
