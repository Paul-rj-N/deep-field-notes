"""Rule-based topic tagging for stories."""

from __future__ import annotations

import re

from .constants import TOPIC_SLUGS
from .text import clean_text

TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "spaceflight": (
        "launch",
        "launched",
        "rocket",
        "spacecraft",
        "satellite",
        "military satellite",
        "orbit",
        "orbital",
        "orbiting",
        "orbiter",
        "iss",
        "international space station",
        "space station",
        "astronaut",
        "artemis",
        "orion",
        "spacex",
        "falcon 9",
        "starship",
        "starliner",
        "soyuz",
        "rover",
        "curiosity",
        "perseverance",
        "lander",
        "docking",
        "spacewalk",
        "reentry",
        "capsule",
        "payload",
        "cargo",
        "resupply",
        "sls",
        "ariane",
        "vulcan",
        "new glenn",
        "boeing",
        "lunar gateway",
        "crewed",
        "uncrewed",
        "human spaceflight",
        "commercial crew",
        "propulsion",
        "engine",
        "jet engine",
        "aircraft",
        "engine test",
        "mission control",
        "spaceport",
        "lunar",
        "lunar surface",
        "moon base",
        "regolith",
        "isru",
        "in-situ resource",
        "space policy",
        "treaty",
        "bepi-colombo",
    ),
    "astronomy": (
        "skywatching",
        "night sky",
        "winter sky",
        "summer sky",
        "spring sky",
        "autumn sky",
        "stargazing",
        "stargazer",
        "telescope",
        "observe",
        "observing",
        "observation",
        "visible",
        "naked eye",
        "moon",
        "full moon",
        "new moon",
        "supermoon",
        "eclipse",
        "lunar eclipse",
        "solar eclipse",
        "meteor",
        "meteor shower",
        "comet",
        "conjunction",
        "opposition",
        "occultation",
        "planet",
        "jupiter",
        "saturn",
        "mars",
        "venus",
        "mercury",
        "neptune",
        "uranus",
        "jovian",
        "flyby",
        "constellation",
        "orion",
        "andromeda",
        "milky way",
        "aurora",
        "solstice",
        "equinox",
        "planetarium",
        "binoculars",
        "star chart",
        "star party",
        "amateur astronomy",
        "zodiac",
        "star",
        "celestial",
        "twilight",
        "horizon",
    ),
    "astrophysics": (
        "galaxy",
        "galaxies",
        "milky way",
        "black hole",
        "exoplanet",
        "exoplanets",
        "hot jupiter",
        "exoplanet atmosphere",
        "habitable zone",
        "biosignature",
        "supernova",
        "neutron star",
        "pulsar",
        "magnetar",
        "quasar",
        "dark matter",
        "dark energy",
        "cosmology",
        "cosmic",
        "universe",
        "gravitational wave",
        "gravitational lens",
        "redshift",
        "nebula",
        "star formation",
        "star cluster",
        "young star",
        "massive star",
        "dying star",
        "stellar",
        "astrophysics",
        "hubble",
        "webb",
        "jwst",
        "space telescope",
        "habitable worlds observatory",
        "spectroscopy",
        "relativity",
        "cosmic ray",
        "big bang",
        "expansion",
        "interstellar",
        "galactic",
        "asteroid",
        "kuiper belt",
        "oort cloud",
        "dwarf planet",
        "protoplanetary",
        "magnetosphere",
        "heliosphere",
        "planet formation",
        "planetary science",
        "mantle",
        "impact",
        "collision",
        "simulation",
        "sun",
        "solar",
        "sunspot",
        "flare",
        "coronal mass ejection",
        "solar wind",
        "space weather",
        "white dwarf",
        "habitability",
        "habitable",
        "tardigrade",
        "water bear",
        "astrobiology",
        "life beyond earth",
        "mars",
        "red planet",
        "europa",
        "icy moon",
        "ocean world",
        "subsurface ocean",
    ),
}

# Longer phrases should beat the single words they contain: "hot jupiter"
# must outrank "jupiter", and "star formation" must outrank "star".
_WEIGHT_TITLE = 4
_WEIGHT_BODY = 1


def _compile(keyword: str) -> re.Pattern[str]:
    # Plural-aware, so "satellites" matches "satellite" and "stars" matches
    # "star" without listing every form by hand.
    return re.compile(rf"(?<!\w){re.escape(keyword)}(?:s|es)?(?!\w)", re.IGNORECASE)


_COMPILED: dict[str, tuple[tuple[int, re.Pattern[str]], ...]] = {
    topic: tuple(
        (2 * len(keyword.split()) - 1, _compile(keyword)) for keyword in keywords
    )
    for topic, keywords in TOPIC_KEYWORDS.items()
}

DEFAULT_TOPIC = "astrophysics"


def classify(title: str | None, summary: str | None = "", default: str = DEFAULT_TOPIC) -> str:
    """Return the best-matching topic slug for a story.

    Title matches carry four times the weight of body matches, and multi-word
    phrases carry more weight than the words inside them. Ties prefer the topic
    that matched the headline, then the canonical topic order.
    """
    title_text = clean_text(title or "").lower()
    body_text = clean_text(summary or "").lower()

    best_topic = default
    best_score = 0
    best_title_score = 0

    for topic in TOPIC_SLUGS:
        title_score = 0
        body_score = 0
        for weight, pattern in _COMPILED[topic]:
            if pattern.search(title_text):
                title_score += weight * _WEIGHT_TITLE
            if pattern.search(body_text):
                body_score += weight * _WEIGHT_BODY

        score = title_score + body_score
        if score > best_score or (
            score == best_score and score > 0 and title_score > best_title_score
        ):
            best_topic = topic
            best_score = score
            best_title_score = title_score

    return best_topic if best_score > 0 else default
