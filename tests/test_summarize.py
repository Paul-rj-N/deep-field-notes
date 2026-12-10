"""Summarizer and topic classifier tests."""

from __future__ import annotations

from deep_field_notes.summarize import (
    ExtractiveSummarizer,
    split_sentences,
    summarize_and_why,
)
from deep_field_notes.tagging import classify

ARTICLE = (
    "Astronomers have found a surprising galaxy in the early universe. "
    "The galaxy appears far more mature than its age suggests. "
    "Its light has travelled for more than thirteen billion years. "
    "The discovery could change the timeline for how quickly galaxies assembled. "
    "Follow-up observations are planned for next year."
)


def test_split_sentences_handles_whitespace():
    assert split_sentences("One.  Two!\nThree?") == ["One.", "Two!", "Three?"]


def test_summarizer_keeps_requested_sentence_count():
    summary = ExtractiveSummarizer().summarize(ARTICLE, max_sentences=3)
    sentences = split_sentences(summary)

    assert 1 <= len(sentences) <= 3
    assert all(sentence in ARTICLE for sentence in sentences)


def test_summarize_and_why_returns_both_parts():
    summary, why = summarize_and_why(ARTICLE, "astrophysics", max_sentences=2)

    assert summary
    assert why
    assert "could change" in why


def test_fallback_why_is_topic_aware_and_deterministic():
    _summary, spaceflight_why = summarize_and_why(
        "A short note about a launch.", "spaceflight", title="A rocket lifts off"
    )
    _summary, astronomy_why = summarize_and_why(
        "A short note about the sky.", "astronomy", title="A quiet night"
    )

    assert spaceflight_why
    assert astronomy_why
    assert spaceflight_why != astronomy_why

    _summary, again = summarize_and_why(
        "A short note about a launch.", "spaceflight", title="A rocket lifts off"
    )
    assert again == spaceflight_why


def test_classify_spaceflight():
    assert classify("SpaceX Falcon 9 launches a new crew to the ISS") == "spaceflight"


def test_classify_astronomy():
    assert classify("Jupiter and the Moon meet in a conjunction") == "astronomy"


def test_classify_astrophysics_by_default():
    assert classify("A quietly strange object in the sky") == "astrophysics"
