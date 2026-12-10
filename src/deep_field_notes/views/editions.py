"""Edition list, review, preview, approval, and sending."""

from __future__ import annotations

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from ..constants import STATUS_APPROVED, STATUS_DRAFT, STATUS_SENT
from ..emailer import (
    MailConfigError,
    SendError,
    render_email,
    send_edition,
    send_test,
)
from ..models import Edition, Send, Subscriber, db, utcnow
from ..services import EditionError, create_edition
from ..validation import is_valid_email, normalize_email

bp = Blueprint("editions", __name__, url_prefix="/editions")


@bp.get("/")
def index():
    editions = Edition.query.order_by(Edition.created_at.desc()).all()
    return render_template("editions.html", editions=editions)


@bp.post("/new")
def create():
    config = current_app.config["APP_CONFIG"]
    try:
        edition = create_edition(config)
    except EditionError as exc:
        flash(str(exc), "error")
        return redirect(url_for("main.dashboard"))

    flash(
        f"Fetched {len(edition.articles)} stories and pre-selected {edition.selected_count}.",
        "success",
    )
    return redirect(url_for("editions.detail", edition_id=edition.id))


@bp.get("/<int:edition_id>")
def detail(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    return render_template("edition_detail.html", edition=edition)


@bp.get("/<int:edition_id>/preview")
def preview(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    config = current_app.config["APP_CONFIG"]
    subscriber = (
        Subscriber.query.filter_by(active=True).order_by(Subscriber.id).first()
    )
    rendered = render_email(config, edition, subscriber)
    response = Response(rendered.html, mimetype="text/html")
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/<int:edition_id>/approve")
def approve(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    if edition.status == STATUS_SENT:
        flash("This edition has already been sent.", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))
    if edition.selected_count == 0:
        flash("Select at least one story before approving.", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    issues = edition.validation_issues
    if issues:
        preview = " ".join(issues[:3])
        more = f" (+{len(issues) - 3} more)" if len(issues) > 3 else ""
        flash(f"Before approving: {preview}{more}", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    edition.status = STATUS_APPROVED
    edition.approved_at = utcnow()
    db.session.commit()
    flash("Edition approved. Preview it, then send.", "success")
    return redirect(url_for("editions.detail", edition_id=edition.id))


@bp.post("/<int:edition_id>/reopen")
def reopen(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    if edition.status == STATUS_SENT:
        flash("Sent editions are locked.", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    edition.status = STATUS_DRAFT
    edition.approved_at = None
    db.session.commit()
    flash("Edition reopened as a draft.", "info")
    return redirect(url_for("editions.detail", edition_id=edition.id))


@bp.post("/<int:edition_id>/send")
def send(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    config = current_app.config["APP_CONFIG"]
    # The hidden marker lets us tell "unchecked" apart from "field missing".
    # A request that never saw the form still defaults to the safe dry run.
    submitted = request.form.get("dry_run_submitted") == "1"
    dry_run = (request.form.get("dry_run") == "on") if submitted else True

    try:
        report = send_edition(current_app, config, edition, dry_run=dry_run)
    except (SendError, MailConfigError) as exc:
        flash(str(exc), "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    if dry_run:
        if report.preview_path is not None:
            flash(f"Dry run written to {report.preview_path}.", "success")
        else:
            flash(f"Dry run wrote {report.sent_count} .eml file(s) to instance/outbox.", "success")
    elif report.ok:
        flash(f"Sent to {report.sent_count} subscriber(s).", "success")
    else:
        flash(
            f"Sent {report.sent_count}, failed {report.failed_count}. Check the report.",
            "warning",
        )
    return redirect(url_for("editions.report", edition_id=edition.id))


@bp.get("/<int:edition_id>/report")
def report(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    sends = (
        Send.query.filter_by(edition_id=edition.id)
        .order_by(Send.id.desc())
        .all()
    )
    return render_template("send_report.html", edition=edition, sends=sends)


@bp.post("/<int:edition_id>/test")
def test(edition_id: int):
    edition = db.get_or_404(Edition, edition_id)
    config = current_app.config["APP_CONFIG"]
    to_email = normalize_email(request.form.get("email"))
    submitted = request.form.get("dry_run_submitted") == "1"
    dry_run = (request.form.get("dry_run") == "on") if submitted else True

    if not is_valid_email(to_email):
        flash("Enter a valid email address for the test.", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    try:
        path = send_test(current_app, config, edition, to_email, dry_run=dry_run)
    except Exception as exc:  # noqa: BLE001 - show SMTP errors in the UI
        current_app.logger.exception("Test send failed")
        flash(f"Test send failed: {exc}", "error")
        return redirect(url_for("editions.detail", edition_id=edition.id))

    if path is not None:
        flash(f"Test dry run written to {path}.", "success")
    else:
        flash(f"Test email sent to {to_email}.", "success")
    return redirect(url_for("editions.detail", edition_id=edition.id))
