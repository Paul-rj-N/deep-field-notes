# Deep Field Notes

A review-first space newsletter generator and sender, built for curious non-experts.

Deep Field Notes pulls a week of space journalism and agency news, tags each story, writes an
extractive summary and a plain-language "why it matters" line — all offline, with no paid APIs —
then puts a human in charge of the final selection, edits, approval, and delivery.

The result is a magazine-style email with a hero image, topic sections, glossary terms explained
inline, a working one-click unsubscribe link, and a dry-run mode that writes `.eml` files instead
of contacting anyone.

![Dashboard](docs/dashboard.jpg)

## Why this project exists

Most "AI newsletter" demos hide the editorial work behind a prompt. This one makes the editorial
work the point:

- **Curate** — 20 candidates from the last seven days, ten selected by default.
- **Explain** — summaries are extractive and local; a glossary of 47 astronomy terms turns jargon
  into tooltips on the web and parentheticals in email.
- **Approve** — drafts can be edited freely; approval is explicit; sent editions are locked.
- **Deliver** — dry-run writes inspectable `.eml` files; live mode uses your SMTP server.
- **Unsubscribe** — every email gets a unique token, and the one-click flow really works.

## Quick start

Requires Python 3.10+ and a network connection for live feeds (the demo works offline).

```powershell
cd deep-field-notes
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

# Optional: copy the environment template
Copy-Item .env.example .env

# Seed a complete demo edition plus three subscribers
flask --app run.py seed-demo

# Start the app on http://127.0.0.1:5000
python run.py
```
Link: http://127.0.0.1:5000

To reset the demo, stop the server, delete `instance/deep_field_notes.sqlite`, and run
`flask --app run.py seed-demo` again.

To try the real pipeline instead of the demo, click **Fetch this week's stories** on the
dashboard. Feeds are fetched concurrently; failures are skipped with a warning.

## The editorial workflow

1. **Fetch** — stories are pulled from five verified feeds, cleaned of site chrome, deduplicated by
   URL and near-identical headlines, filtered for relevance, and capped at 20 candidates.
2. **Review** — tick stories in or out, reorder within a topic, edit the headline, topic, summary,
   and "why it matters" line. The live iframe shows the exact email HTML. Ten stories are selected
   by default, scored for substance and recency and spread across the three topics.
3. **Approve** — approval unlocks delivery. Reopening returns it to draft.
4. **Dry run** — writes one `.eml` per active subscriber under `instance/outbox/edition-<id>/`.
   Nothing leaves the machine, and the edition stays unlocked.
5. **Send** — with SMTP configured, uncheck dry-run to deliver. Successes are recorded per
   subscriber, failures show their error, and the edition locks once every active subscriber has a
   successful send.

![Edition review](docs/edition.jpg)

## The email

Every edition is a single responsive table with a dark masthead, a hero image, topic sections,
source/date metadata, the summary, the highlighted "why it matters" line, and a per-recipient
unsubscribe link.

![Rendered email](docs/email.jpg)

## Email delivery

Delivery settings live in `.env` (never in `config.yaml`):

```dotenv
SECRET_KEY=replace-with-a-long-random-string
BASE_URL=http://127.0.0.1:5000

SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls        # starttls | ssl | none
SMTP_USER=you@example.com
SMTP_PASSWORD=app-password
EMAIL_FROM=you@example.com

MAIL_DRY_RUN=true
```

`MAIL_DRY_RUN` only sets the UI default; the send form still lets you choose. Without
`SMTP_HOST` and `EMAIL_FROM`, the app stays fully usable in dry-run mode.

If you deliver to anyone outside your machine, set `BASE_URL` to a URL they can reach (for
example an HTTPS tunnel). The unsubscribe link — and the demo hero image — are built from it.

The generated email includes:

- `List-Unsubscribe` and `List-Unsubscribe-Post` headers for one-click clients;
- a visible unsubscribe link backed by a per-subscriber token;
- inline definitions for the first use of each glossary term;
- a plain-text alternative for every HTML message.

## Sources

| Source | Feed | Limit |
| --- | --- | --- |
| NASA | `https://www.nasa.gov/feed/` | 5 |
| Space.com | `https://www.space.com/feeds/all` | 5 |
| Universe Today | `https://www.universetoday.com/feed/` | 5 |
| Phys.org Space News | `https://phys.org/rss-feed/space-news/` | 5 |
| Astronomy Magazine | `https://www.astronomy.com/feed/` | 5 |

The hero image comes from NASA's Image of the Day feed, with a story image as fallback and a
bundled Hubble Ultra Deep Field image for the demo edition.

All limits, feed URLs, and topic keywords are configurable in `config.yaml` and
`src/deep_field_notes/tagging.py`.

The fetcher also drops entertainment, shopping, history-column, and evergreen utility pages
(full-moon calendars, "sky tonight" pages, picture-of-the-day posts). Add deployment-specific
rules without touching code:

```yaml
newsletter:
  topic_balance: true       # spread the default selection across topics
  exclude_keywords: ["sponsored", "webinar"]
  exclude_url_parts: ["/partner-content/"]
```

## How the "AI" stays offline

- **Summaries** are extractive: sentences are scored by normalised word frequency, the best two or
  three are kept in original order, and the reader never sees invented facts. Truncated feed
  fragments and site boilerplate ("Continue reading…", "appeared first on…") are removed first.
- **Why it matters** reuses a remaining sentence that contains a forward-looking impact marker
  ("could reveal", "paves the way", "for the first time"), otherwise falls back to a
  subtopic-specific human-written line chosen deterministically from the headline.
- **Topics** are rule-based keyword scores. Headline matches carry four times the weight of body
  matches, multi-word phrases outrank the single words inside them, and plurals are handled.
- **Selection** scores each story for summary length, completeness, recency, and headline quality,
  then fills topic quotas (4/3/3 for ten stories) before backfilling from the strongest remaining
  stories.
- **Glossary** terms are matched with plural-aware regexes and glossed once per story.

No API keys, no model downloads, no per-token costs.

## Project layout

```
deep-field-notes/
├── config.yaml                  # sources, limits, branding
├── run.py                       # flask --app run.py ...
├── src/deep_field_notes/
│   ├── __init__.py              # app factory, filters, blueprints
│   ├── config.py                # YAML loader + validation
│   ├── models.py                # Edition, Article, Subscriber, Send
│   ├── fetcher.py               # RSS/Atom parsing + NASA hero
│   ├── text.py                  # feed cleaning, title matching, quote checks
│   ├── filters.py               # off-topic and evergreen story filters
│   ├── summarize.py             # extractive summaries + why it matters
│   ├── tagging.py               # keyword topic classifier
│   ├── glossary.py              # web tooltips, email parentheticals
│   ├── emailer.py               # render, SMTP, dry-run .eml, send log
│   ├── services.py              # build editions from candidates
│   ├── demo.py                  # 12-story seeded edition
│   ├── views/                   # dashboard, editions, articles, subscribers
│   ├── templates/               # editorial UI + email templates
│   └── static/                  # CSS, JS, local HTMX, demo hero
└── tests/                       # pytest suite
```

## Data model

- **Edition** — title, status (`draft` → `approved` → `sent`), hero metadata, timestamps.
- **Article** — per-edition story with topic, summary, why-it-matters, selection, position.
- **Subscriber** — email, optional name, active flag, unique unsubscribe token.
- **Send** — per-recipient attempt with mode (`dry_run` or live), status, error, timestamp.

Deactivating a subscriber is the admin-side removal: they are excluded from every send, but the
row stays so the delivery history remains auditable. The same flag is set by the unsubscribe link.

SQLite lives at `instance/deep_field_notes.sqlite`. Dry-run artifacts live under
`instance/outbox/`.

## Tests

```powershell
python -m pytest
```

The suite covers feed parsing, cleaning, and deduplication, relevance filters, extractive summaries,
topic tagging, balanced default selection, glossary rendering for web/email/text, CSV subscriber
import, approval validation, test sends, the approve → dry-run → report workflow, unsubscribe
tokens, and sent-edition locking.

## Notes and limitations

- Built for localhost only: no authentication, bind address `127.0.0.1`.
- Feeds change without notice. A failed source is skipped, not fatal; check the terminal warning.
- The summarizer is deliberately extractive. For sharper prose, edit the summary by hand — the
  review screen exists for exactly that.
- Hero images are hot-linked from NASA for live editions and bundled for the demo.
- The demo's story URLs are placeholders; everything else in the demo uses the real workflow.
