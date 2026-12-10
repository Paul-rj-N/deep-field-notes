"""Glossary rendering tests."""

from __future__ import annotations

from deep_field_notes.glossary import glossify_email, glossify_text, glossify_web, terms_in

TEXT = "The galaxy is huge. Another galaxy sits nearby. A nebula glows."


def test_web_glosses_only_first_use():
    html = str(glossify_web(TEXT))

    assert html.count('class="glossary-term"') == 2
    assert "Another galaxy sits nearby" in html
    assert "huge gravitationally bound system" in html


def test_email_glosses_inline():
    html = str(glossify_email(TEXT))

    assert "(a huge gravitationally bound system of stars, gas, and dust)" in html
    assert html.count("a cloud of gas and dust") == 1


def test_text_version_has_no_markup():
    text = glossify_text("A galaxy and an exoplanet.")

    assert "<abbr" not in text
    assert "galaxy (a huge gravitationally bound system" in text


def test_terms_in_returns_canonical_names_once():
    assert terms_in(TEXT) == ["galaxy", "nebula"]


def test_plural_forms_are_matched():
    assert terms_in("Many galaxies and two exoplanets.") == ["galaxy", "exoplanet"]


def test_html_is_escaped():
    html = str(glossify_web("<script>alert(1)</script> galaxy"))

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
