"""End-to-end editorial workflow tests."""

from __future__ import annotations

import io
from pathlib import Path

from deep_field_notes.constants import STATUS_APPROVED, STATUS_SENT
from deep_field_notes.demo import seed_demo
from deep_field_notes.emailer import render_email
from deep_field_notes.models import Article, Edition, Send, Subscriber, db


def _seed(app):
    with app.app_context():
        config = app.config["APP_CONFIG"]
        edition = seed_demo(config)
        first = edition.selected_articles[0]
        return edition.id, first.id


def test_demo_edition_has_expected_shape(app):
    edition_id, _ = _seed(app)

    with app.app_context():
        edition = db.session.get(Edition, edition_id)
        assert len(edition.articles) == 12
        assert edition.selected_count == 10
        assert edition.hero_image_url.endswith("/static/demo/hero.jpg")
        assert edition.hero_title


def test_dashboard_and_edition_pages_render(app, client):
    edition_id, _ = _seed(app)

    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert b"Recent editions" in dashboard.data

    detail = client.get(f"/editions/{edition_id}")
    assert detail.status_code == 200
    assert b"Selected stories" in detail.data
    assert b"Candidate pool" in detail.data

    settings = client.get("/settings")
    assert settings.status_code == 200
    assert b"Glossary" in settings.data


def test_preview_uses_exact_email_and_unsubscribe_token(app, client):
    edition_id, _ = _seed(app)

    with app.app_context():
        token = Subscriber.query.order_by(Subscriber.id).first().token
        edition = db.session.get(Edition, edition_id)
        subscriber = Subscriber.query.filter_by(active=True).order_by(Subscriber.id).first()
        expected = render_email(app.config["APP_CONFIG"], edition, subscriber).html

    response = client.get(f"/editions/{edition_id}/preview")

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert response.get_data(as_text=True) == expected
    assert b"a huge gravitationally bound system of stars, gas, and dust" in response.data
    assert token.encode() in response.data
    assert b"Unsubscribe" in response.data


def test_article_edit_and_htmx_toggle(app, client):
    edition_id, article_id = _seed(app)

    response = client.post(
        f"/articles/{article_id}",
        data={
            "title": "A sharper headline",
            "summary": "A short summary about a galaxy.",
            "why_it_matters": "Because the universe is large.",
            "topic": "astronomy",
            "selected": "on",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        article = db.session.get(Article, article_id)
        assert article.title == "A sharper headline"
        assert article.topic == "astronomy"
        assert article.selected is True

    toggle = client.post(
        f"/articles/{article_id}/toggle", headers={"HX-Request": "true"}
    )
    assert toggle.status_code == 200
    assert b"<html" not in toggle.data
    assert b"article-lists" in toggle.data

    with app.app_context():
        assert db.session.get(Article, article_id).selected is False


def test_edition_cannot_be_approved_with_a_blank_summary(app, client):
    edition_id, _ = _seed(app)

    with app.app_context():
        article = db.session.get(Edition, edition_id).selected_articles[0]
        article.summary = ""
        db.session.commit()
        title = article.title

    response = client.post(
        f"/editions/{edition_id}/approve", follow_redirects=True
    )
    assert b"needs a summary" in response.data

    with app.app_context():
        edition = db.session.get(Edition, edition_id)
        assert edition.status != STATUS_APPROVED
        assert any(title in issue for issue in edition.validation_issues)


def test_approve_dry_run_and_report(app, client):
    edition_id, _ = _seed(app)

    approve = client.post(f"/editions/{edition_id}/approve")
    assert approve.status_code == 302

    with app.app_context():
        assert db.session.get(Edition, edition_id).status == STATUS_APPROVED

    send = client.post(
        f"/editions/{edition_id}/send",
        data={"dry_run": "on", "dry_run_submitted": "1"},
        follow_redirects=True,
    )
    assert send.status_code == 200
    assert b"Send report" in send.data

    with app.app_context():
        edition = db.session.get(Edition, edition_id)
        assert edition.status == STATUS_APPROVED
        sends = Send.query.filter_by(edition_id=edition_id).all()
        assert len(sends) == 3
        assert all(send.dry_run for send in sends)

    outbox = Path(app.config["OUTBOX_DIR"]) / f"edition-{edition_id}"
    files = sorted(outbox.glob("*.eml"))
    assert len(files) == 3

    eml = files[0].read_text(encoding="utf-8", errors="replace")
    assert "List-Unsubscribe:" in eml
    assert "List-Unsubscribe-Post: List-Unsubscribe=One-Click" in eml
    assert "Deep Field Notes" in eml


def test_send_test_writes_an_eml_with_preview_unsubscribe(app, client):
    edition_id, _ = _seed(app)

    response = client.post(
        f"/editions/{edition_id}/test",
        data={
            "email": "reviewer@example.com",
            "dry_run": "on",
            "dry_run_submitted": "1",
        },
        follow_redirects=True,
    )

    assert b"Test dry run written" in response.data
    path = (
        Path(app.config["OUTBOX_DIR"])
        / f"edition-{edition_id}"
        / "test-reviewer_at_example.com.eml"
    )
    assert path.exists()
    eml = path.read_text(encoding="utf-8", errors="replace")
    assert "/unsubscribe/preview" in eml


def test_unchecking_dry_run_attempts_live_delivery(app, client):
    edition_id, _ = _seed(app)
    client.post(f"/editions/{edition_id}/approve")

    response = client.post(
        f"/editions/{edition_id}/send",
        data={"dry_run_submitted": "1"},
        follow_redirects=True,
    )

    assert b"Missing SMTP_HOST" in response.data
    with app.app_context():
        assert Send.query.filter_by(edition_id=edition_id).count() == 0
        assert db.session.get(Edition, edition_id).status == STATUS_APPROVED


def test_sent_edition_is_locked(app, client):
    edition_id, article_id = _seed(app)

    with app.app_context():
        edition = db.session.get(Edition, edition_id)
        edition.status = STATUS_SENT
        db.session.commit()

    response = client.post(
        f"/articles/{article_id}",
        data={"title": "Should not save"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"locked" in response.data.lower()

    with app.app_context():
        assert db.session.get(Article, article_id).title != "Should not save"

    toggle = client.post(f"/articles/{article_id}/toggle")
    assert toggle.status_code == 409


def test_unsubscribe_flow(app, client):
    _edition_id, _article_id = _seed(app)

    with app.app_context():
        subscriber = Subscriber.query.order_by(Subscriber.id).first()
        token = subscriber.token
        subscriber_id = subscriber.id

    confirm = client.get(f"/unsubscribe/{token}")
    assert confirm.status_code == 200
    assert b"Yes, unsubscribe me" in confirm.data

    done = client.post(f"/unsubscribe/{token}")
    assert done.status_code == 200
    assert b"You are unsubscribed" in done.data

    with app.app_context():
        assert db.session.get(Subscriber, subscriber_id).active is False

    again = client.get(f"/unsubscribe/{token}")
    assert b"already off the list" in again.data


def test_unknown_unsubscribe_token(app, client):
    response = client.get("/unsubscribe/not-a-real-token")
    assert response.status_code == 404
    assert b"not active" in response.data


def test_preview_unsubscribe_page_is_not_an_error(app, client):
    response = client.get("/unsubscribe/preview")
    assert response.status_code == 200
    assert b"This is a preview" in response.data


def test_add_and_import_subscribers(app, client):
    response = client.post(
        "/subscribers/",
        data={"email": "reader@example.com", "name": "Reader"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"reader@example.com" in response.data

    csv_bytes = (
        b"email,name\n"
        b"new@example.com,New Person\n"
        b"reader@example.com,Duplicate\n"
        b"not-an-email,Bad\n"
    )
    upload = client.post(
        "/subscribers/import",
        data={"file": (io.BytesIO(csv_bytes), "subscribers.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert upload.status_code == 200
    assert b"Imported 1" in upload.data

    with app.app_context():
        emails = {subscriber.email for subscriber in Subscriber.query.all()}
        assert "new@example.com" in emails
        assert Subscriber.query.filter_by(email="reader@example.com").count() == 1


def test_seed_demo_cli(runner, app):
    result = runner.invoke(args=["seed-demo"])

    assert result.exit_code == 0
    assert "Created demo edition" in result.output
