"""Seeded demo content so reviewers can explore without network access."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .config import AppConfig
from .fetcher import Candidate, Hero
from .models import Edition, Subscriber, db
from .services import build_edition


DEMO_ARTICLES: tuple[dict[str, object], ...] = (
    {
        "title": "Webb spots a surprisingly grown-up galaxy in the early universe",
        "source": "NASA",
        "url": "https://example.com/deep-field-notes/demo/webb-early-galaxy",
        "summary": (
            "A distant galaxy seen by the James Webb Space Telescope looks far more mature than its age suggests. "
            "Its light has been travelling for more than 13 billion years, so astronomers are seeing it as it was in the universe's infancy. "
            "The finding adds to a growing debate about how quickly the first galaxies assembled."
        ),
        "why": "If galaxies grew up faster than expected, our timeline for the early universe may need revising.",
        "days_ago": 0,
        "topic": "astrophysics",
    },
    {
        "title": "A nearby exoplanet may have a thick, cloudy atmosphere",
        "source": "Space.com",
        "url": "https://example.com/deep-field-notes/demo/exoplanet-clouds",
        "summary": (
            "Astronomers used a transit observation to probe the air around a planet orbiting a nearby star. "
            "The data hint at a thick layer of clouds or haze, which can hide the chemical fingerprints researchers are looking for. "
            "Follow-up observations will try to separate the planet's atmosphere from the star's glare."
        ),
        "why": "Clouds are a nuisance for planet-hunters, but they also shape whether a world could support life.",
        "days_ago": 0,
        "topic": "astrophysics",
    },
    {
        "title": "NASA clears Artemis III hardware for its next test milestone",
        "source": "NASA",
        "url": "https://example.com/deep-field-notes/demo/artemis-hardware",
        "summary": (
            "Engineers have finished a round of testing on hardware that will help carry astronauts toward the Moon. "
            "The next milestone focuses on the systems that keep a crew alive and talking to mission control. "
            "Artemis III is still years away, but each test retires a little more risk."
        ),
        "why": "Moon missions are built out of thousands of small, unglamorous tests like this one.",
        "days_ago": 1,
        "topic": "spaceflight",
    },
    {
        "title": "A new meteor shower could light up the sky this weekend",
        "source": "Astronomy Magazine",
        "url": "https://example.com/deep-field-notes/demo/meteor-shower",
        "summary": (
            "A trail of dust left by a comet may produce a short, sharp meteor shower before dawn. "
            "Forecasters are unsure how many meteors will appear, which is part of the fun. "
            "Find a dark spot, let your eyes adjust for twenty minutes, and look up."
        ),
        "why": "Meteor showers are one of the few astronomical events that reward absolutely no equipment.",
        "days_ago": 1,
        "topic": "astronomy",
    },
    {
        "title": "Astronomers catch a pulsar switching on and off",
        "source": "Universe Today",
        "url": "https://example.com/deep-field-notes/demo/pulsar-switch",
        "summary": (
            "A pulsar has been observed changing between two distinct brightness states. "
            "The switch may come from the way its magnetic field interacts with surrounding plasma. "
            "Pulsars are already precise cosmic clocks, so understanding their quirks matters."
        ),
        "why": "A better model of pulsars helps astronomers use them to test gravity and map the galaxy.",
        "days_ago": 2,
        "topic": "astrophysics",
    },
    {
        "title": "The ISS gets a new solar array in a six-hour spacewalk",
        "source": "Space.com",
        "url": "https://example.com/deep-field-notes/demo/iss-solar-array",
        "summary": (
            "Two astronauts installed and unfolded a new roll-out solar array outside the International Space Station. "
            "The upgrade adds power for experiments and daily operations. "
            "Spacewalks remain one of the most demanding jobs in human spaceflight."
        ),
        "why": "Keeping the station powered is what lets it keep producing science year after year.",
        "days_ago": 3,
        "topic": "spaceflight",
    },
    {
        "title": "Jupiter and the Moon meet in a bright pre-dawn conjunction",
        "source": "Astronomy Magazine",
        "url": "https://example.com/deep-field-notes/demo/jupiter-moon-conjunction",
        "summary": (
            "Jupiter and a crescent Moon will appear close together in the eastern sky before sunrise. "
            "The pair fits easily in the same field of view, even for phone cameras. "
            "No telescope is required, though binoculars will reveal Jupiter's brightest moons."
        ),
        "why": "It is a gentle reminder that the solar system is a place you can watch move.",
        "days_ago": 3,
        "topic": "astronomy",
    },
    {
        "title": "A supernova remnant reveals how star stuff gets recycled",
        "source": "Phys.org Space News",
        "url": "https://example.com/deep-field-notes/demo/supernova-recycling",
        "summary": (
            "A new map of a supernova remnant shows hot gas mixing with cooler material at its edges. "
            "The turbulence may help explain how heavy elements escape exploding stars and seed the next generation of stars. "
            "The observations combine X-ray and radio data."
        ),
        "why": "The calcium in your bones and the iron in your blood were forged in stars like this one.",
        "days_ago": 4,
        "topic": "astrophysics",
    },
    {
        "title": "A tiny moon may be hiding an ocean beneath its icy shell",
        "source": "Universe Today",
        "url": "https://example.com/deep-field-notes/demo/icy-moon-ocean",
        "summary": (
            "Measurements of a small moon's orbit suggest its interior is not rigid all the way through. "
            "A layer of liquid water could explain the subtle wobble. "
            "Future missions may be able to confirm it with radar or gravity measurements."
        ),
        "why": "Ocean worlds are among the most promising places to look for life beyond Earth.",
        "days_ago": 4,
        "topic": "astrophysics",
    },
    {
        "title": "Ariane 6 lifts off on a rideshare mission for European science",
        "source": "Space.com",
        "url": "https://example.com/deep-field-notes/demo/ariane-6-rideshare",
        "summary": (
            "Ariane 6 carried a cluster of small satellites into orbit on a shared launch. "
            "Rideshare missions let smaller teams reach space without buying an entire rocket. "
            "The payloads include Earth-observation and technology-demonstration experiments."
        ),
        "why": "Cheaper, shared launches are quietly expanding who gets to do science in orbit.",
        "days_ago": 5,
        "topic": "spaceflight",
    },
    {
        "title": "How to see the Kuiper Belt's brightest dwarf planet this month",
        "source": "Astronomy Magazine",
        "url": "https://example.com/deep-field-notes/demo/dwarf-planet",
        "summary": (
            "A dwarf planet in the Kuiper Belt is at its brightest for the year, though it still looks like a faint star. "
            "A small telescope and a star chart are enough to find it. "
            "The challenge is the point: you are spotting an icy world billions of kilometres away."
        ),
        "why": "Seeing a Kuiper Belt object with your own eyes makes the outer solar system feel real.",
        "days_ago": 5,
        "topic": "astronomy",
    },
    {
        "title": "A rogue planet is drifting through the galaxy without a star",
        "source": "Phys.org Space News",
        "url": "https://example.com/deep-field-notes/demo/rogue-planet",
        "summary": (
            "Astronomers have found evidence of a planet-sized object moving through interstellar space without a host star. "
            "It was spotted through gravitational lensing, which briefly magnified the light of a background star. "
            "Rogue planets may be surprisingly common, but they are extremely hard to find."
        ),
        "why": "Worlds without suns challenge the simple picture of how planetary systems form.",
        "days_ago": 6,
        "topic": "astrophysics",
    },
)


def seed_demo(config: AppConfig) -> Edition:
    now = datetime.now(timezone.utc)
    candidates = [
        Candidate(
            title=str(item["title"]),
            url=str(item["url"]),
            source=str(item["source"]),
            summary=str(item["summary"]),
            published_at=now - timedelta(days=int(item["days_ago"])),
        )
        for item in DEMO_ARTICLES
    ]

    hero = Hero(
        title="The Hubble Ultra Deep Field",
        image_url=f"{config.base_url}/static/demo/hero.jpg",
        link="https://esahubble.org/images/heic0611b/",
        credit="NASA, ESA, and the Hubble Legacy Team",
        explanation=(
            "Nearly every smudge of light in this image is a galaxy. "
            "Some of them are billions of light-years away, which means we are seeing them as they looked in the distant past."
        ),
    )

    edition = build_edition(
        config,
        candidates,
        hero,
        now=now,
        title=f"{config.name} — Demo Edition",
        is_demo=True,
    )

    # The demo stories ship with hand-written topics and "why" lines so the
    # seeded edition reads like a finished issue, not a raw pipeline dump.
    for article, item in zip(edition.articles, DEMO_ARTICLES):
        article.summary = str(item["summary"])
        article.why_it_matters = str(item["why"])
        article.topic = str(item["topic"])

    # A balanced demo issue: 3 spaceflight, 3 astronomy, 4 astrophysics.
    demo_selection = {0, 1, 2, 3, 5, 6, 7, 8, 9, 10}
    for index, article in enumerate(edition.articles):
        article.selected = index in demo_selection
    db.session.commit()

    if db.session.query(Subscriber).count() == 0:
        db.session.add_all(
            [
                Subscriber(email="ada@example.com", name="Ada"),
                Subscriber(email="mira@example.com", name="Mira"),
                Subscriber(email="leo@example.com", name="Leo"),
            ]
        )
        db.session.commit()

    return edition
