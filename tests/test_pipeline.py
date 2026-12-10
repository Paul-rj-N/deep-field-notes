"""Pipeline quality tests: cleaning, filtering, tagging, summaries, selection."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from deep_field_notes.fetcher import Candidate, Hero
from deep_field_notes.filters import StoryFilter
from deep_field_notes.services import _candidate_quality, build_edition
from deep_field_notes.summarize import (
    ExtractiveSummarizer,
    split_sentences,
    summarize_and_why,
    why_for,
)
from deep_field_notes.tagging import classify
from deep_field_notes.text import clean_text, is_quote_only


def test_clean_text_removes_continue_reading_and_post_credit():
    raw = (
        'The sky is blue tonight. Continue reading "A story about the sky" '
        "The post A story about the sky appeared first on Astronomy Magazine."
    )

    assert clean_text(raw) == "The sky is blue tonight."


def test_clean_text_removes_truncation_markers():
    assert clean_text("The mission launched roughly five years […]") == (
        "The mission launched roughly five years"
    )
    assert clean_text("The data was still arriving ...") == "The data was still arriving"
    assert clean_text("A partial sentence with a stray quote\"") == (
        "A partial sentence with a stray quote"
    )
    assert clean_text("Activities during the day (all") == "Activities during the day"


def test_clean_text_inserts_missing_space_before_boilerplate():
    cleaned = clean_text("The feed cut off back toContinue reading the rest")

    assert "Continue reading" not in cleaned
    assert cleaned == "The feed cut off back to"


def test_quote_only_detection():
    assert is_quote_only('"This is the only thing the feed gave us."')
    assert not is_quote_only(
        '"First sentence of a quote." "Second sentence of a quote."'
    )
    assert not is_quote_only("A normal sentence about a mission.")


def test_filter_drops_entertainment_and_evergreen_pages():
    story_filter = StoryFilter()

    assert not story_filter.allows(
        "'Voltron' movie gets its 1st teaser trailer",
        "Giant mechs and 80s nostalgia.",
        "https://www.space.com/entertainment/space-movies-shows/voltron",
    )
    assert not story_filter.allows(
        "2026 Full Moon calendar: When to see the Full Moon",
        "The phenomenon of a Full Moon arises when Earth is between the Sun and Moon.",
        "https://www.astronomy.com/observing/full-moon-calendar-dates-times-types/",
    )
    assert not story_filter.allows(
        "The Sky Today on Thursday, December 3",
        "Looking for a sky event this week?",
        "https://www.astronomy.com/observing/the-sky-today-thursday-december-3-2026/",
    )
    assert story_filter.allows(
        "NASA clears Artemis III hardware for its next test milestone",
        "Engineers finished a round of testing.",
        "https://www.nasa.gov/artemis/",
    )
    assert not story_filter.allows(
        "NASA Hybrid Jet Engine Project Yields Successes",
        "The aeronautics team tested a more efficient aircraft engine.",
        "https://www.nasa.gov/aeronautics/",
    )


def test_filter_accepts_deployment_specific_rules():
    story_filter = StoryFilter(extra_keywords=("sponsored",))

    assert not story_filter.allows("Sponsored: a new telescope", "", "https://example.com/a")
    assert story_filter.allows("A new telescope", "", "https://example.com/a")


def test_filter_only_treats_ambiguous_words_as_off_topic_in_titles():
    story_filter = StoryFilter()

    assert story_filter.allows(
        "NASA tests a lightweight solar array",
        "The thin-film is lighter than the panels it replaces.",
        "https://www.nasa.gov/solar-array/",
    )
    assert not story_filter.allows(
        "A new movie about the Moon",
        "The film opens next month.",
        "https://example.com/story",
    )


def test_classify_fixes_plural_and_phrase_cases():
    assert (
        classify(
            "Russia tells the UN it will no longer report its military satellites, "
            "violating a 50-year agreement"
        )
        == "spaceflight"
    )
    assert (
        classify("Milky Way's gravity is quietly making 'hot Jupiters,' study finds")
        == "astrophysics"
    )
    assert (
        classify(
            "Zapping Moon Dirt With Electricity Could Keep Future Astronauts Breathing",
            "The oxygen is held in the regolith; in-situ resource utilization (ISRU) "
            "could extract it on the lunar surface.",
        )
        == "spaceflight"
    )
    assert (
        classify(
            "Winter stars seem brighter, but not for the reason you might think",
            "The winter sky has a reputation for sparkling stars.",
        )
        == "astronomy"
    )
    assert (
        classify(
            "Simulations reveal the likely fate of Mercury's ejected mantle",
            "A dramatic impact stripped away much of the mantle; collisions broke the "
            "ejected material into dust.",
        )
        == "astrophysics"
    )
    assert (
        classify(
            "Designing the 'eyes' of NASA's next great space telescope",
            "The Habitable Worlds Observatory will study distant galaxies and "
            "Earth-sized planets.",
        )
        == "astrophysics"
    )
    assert (
        classify(
            "Colliding Sunspots Generate Powerful Flares",
            "New simulations show how colliding sunspots drive the Sun's most powerful "
            "X-flares and coronal mass ejections.",
        )
        == "astrophysics"
    )


def test_summary_excludes_site_boilerplate():
    messy = (
        "Engineers finished a round of testing on the new hardware. "
        "The next milestone focuses on the systems that keep a crew alive. "
        "A third sentence adds useful context about the schedule. "
        'Continue reading "Hardware test" The post Hardware test appeared first on NASA.'
    )

    summary = ExtractiveSummarizer().summarize(messy, max_sentences=3)

    assert "Continue reading" not in summary
    assert "appeared first on" not in summary
    assert 1 <= len(split_sentences(summary)) <= 3


def test_summary_drops_truncated_final_fragment():
    text = (
        "Engineers finished a round of testing on the new hardware. "
        "The next milestone focuses on the systems that keep a crew alive. "
        "When it launched roughly five years"
    )

    summary = ExtractiveSummarizer().summarize(text, max_sentences=3)

    assert not summary.endswith("five years")
    assert len(split_sentences(summary)) == 2


def test_summary_drops_truncated_tail_even_under_sentence_limit():
    text = (
        "NASA will share progress toward a sustained lunar presence. "
        "The agency will take part in activities during the day"
    )

    summary = ExtractiveSummarizer().summarize(text, max_sentences=3)

    assert summary == "NASA will share progress toward a sustained lunar presence."


def test_why_line_uses_story_context_instead_of_generic_fallback():
    _summary, why = summarize_and_why(
        "A new process extracts oxygen from lunar regolith using electricity.",
        "spaceflight",
        title="Zapping Moon Dirt With Electricity Could Keep Future Astronauts Breathing",
    )

    assert "moon" in why.lower() or "lunar" in why.lower()
    assert why != why_for("", "spaceflight")


def test_why_line_is_stable_for_the_same_story():
    first = why_for("Colliding Sunspots Generate Powerful Flares", "astrophysics")
    second = why_for("Colliding Sunspots Generate Powerful Flares", "astrophysics")

    assert first == second
    assert "sun" in first.lower() or "solar" in first.lower()


def test_why_line_can_avoid_repeating_an_earlier_line():
    first = why_for("Tiny tardigrades could survive on Mars", "astrophysics")
    second = why_for(
        "Long Live the Water Bears", "astrophysics", avoid={first}
    )

    assert second != first


def test_personnel_story_scores_below_mission_story():
    now = datetime.now(timezone.utc)
    summary = _summary_for("The agency announced the change")

    retirement = Candidate(
        title="NASA Head of Human Spaceflight to Retire After 19 Years",
        url="https://example.com/retirement",
        source="Test",
        summary=summary,
        published_at=now,
    )
    mission = Candidate(
        title="NASA mission launches to study a distant moon",
        url="https://example.com/mission",
        source="Test",
        summary=summary,
        published_at=now,
    )

    assert _candidate_quality(mission, now, summary) > _candidate_quality(
        retirement, now, summary
    )


def _summary_for(prefix: str, sentences: int = 3) -> str:
    body = [
        f"{prefix} is the subject of a new report released today.",
        "Researchers described the work in detail during a briefing.",
        "More measurements are planned for later this year.",
        "The team says the next round of analysis will take several months.",
    ]
    return " ".join(body[:sentences])


def _candidates(now: datetime) -> list[Candidate]:
    topics = {
        "spaceflight": "Rocket launch clears the tower on a test flight",
        "astronomy": "Jupiter and the Moon meet in a conjunction tonight",
        "astrophysics": "A galaxy survey finds a distant supernova",
    }
    candidates: list[Candidate] = []
    for index in range(6):
        for topic, title in topics.items():
            candidates.append(
                Candidate(
                    title=f"{title} ({index + 1})",
                    url=f"https://example.com/{topic}/{index}",
                    source="Test",
                    summary=_summary_for(f"The {topic} story {index + 1}"),
                    published_at=now,
                )
            )
    return candidates


def _topic_counts(edition) -> dict[str, int]:
    counts = {"spaceflight": 0, "astronomy": 0, "astrophysics": 0}
    for article in edition.articles:
        if article.selected:
            counts[article.topic] += 1
    return counts


def test_default_selection_is_balanced_across_topics(app):
    now = datetime.now(timezone.utc)
    with app.app_context():
        config = app.config["APP_CONFIG"]
        edition = build_edition(config, _candidates(now), now=now)

        assert edition.selected_count == 10
        assert _topic_counts(edition) == {
            "spaceflight": 4,
            "astronomy": 3,
            "astrophysics": 3,
        }


def test_balance_can_be_disabled(app):
    now = datetime.now(timezone.utc)
    with app.app_context():
        config = app.config["APP_CONFIG"]
        candidates = _candidates(now)
        # Make astrophysics stories clearly stronger and the rest thin.
        candidates = [
            replace(
                candidate,
                summary=_summary_for("The astrophysics story", sentences=4) * 2,
            )
            if "galaxy" in candidate.title
            else replace(candidate, summary="A brief note.")
            for candidate in candidates
        ]
        newsletter = replace(config.newsletter, topic_balance=False)
        config = replace(config, newsletter=newsletter)

        edition = build_edition(config, candidates, now=now)
        counts = _topic_counts(edition)

        assert counts["astrophysics"] == 6


def test_hero_story_is_not_repeated_in_the_article_list(app):
    now = datetime.now(timezone.utc)
    with app.app_context():
        config = app.config["APP_CONFIG"]
        candidates = _candidates(now)
        hero = Hero(
            title="Astronaut Installs IROSA",
            image_url="https://example.com/hero.jpg",
            link="https://example.com/spaceflight/0",
            credit="NASA",
            explanation="A spacewalk outside the station.",
        )

        edition = build_edition(config, candidates, hero, now=now)

        assert edition.hero_title == "Astronaut Installs IROSA"
        assert all(
            article.url != "https://example.com/spaceflight/0"
            for article in edition.articles
        )
