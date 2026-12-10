"""A small astronomy glossary that glosses jargon for non-experts.

Web view: the first use of a term becomes an ``<abbr>`` tooltip.
Email view: the first use becomes an inline parenthetical definition.
"""

from __future__ import annotations

import re

from markupsafe import Markup, escape

GLOSSARY: dict[str, str] = {
    "exoplanet": "a planet that orbits a star other than the Sun",
    "galaxy": "a huge gravitationally bound system of stars, gas, and dust",
    "nebula": "a cloud of gas and dust in space, often where stars are born or die",
    "supernova": "the explosive death of a massive star",
    "black hole": "a region where gravity is so strong that nothing, not even light, can escape",
    "light-year": "the distance light travels in one year, about 9.46 trillion kilometres",
    "parsec": "a distance unit used by astronomers, about 3.26 light-years",
    "redshift": "the stretching of light toward red wavelengths as an object moves away or space expands",
    "transit": "when a planet passes in front of its star and briefly dims the star's light",
    "spectroscopy": "splitting light into wavelengths to learn what an object is made of",
    "gravitational lensing": "the bending of light by gravity, which can magnify distant objects",
    "dark matter": "invisible matter that exerts gravity but does not emit light",
    "dark energy": "the mysterious influence accelerating the expansion of the universe",
    "cosmic microwave background": "the faint afterglow of the Big Bang, spread across the sky",
    "accretion disk": "a swirling disk of gas and dust around a massive object",
    "event horizon": "the boundary around a black hole beyond which nothing can escape",
    "pulsar": "a rapidly spinning neutron star that sweeps beams of radiation across space",
    "magnetar": "a neutron star with an extremely strong magnetic field",
    "neutron star": "the dense remnant left behind when a massive star collapses",
    "quasar": "an extremely bright active galaxy powered by a supermassive black hole",
    "aurora": "colourful lights caused by charged particles hitting Earth's atmosphere",
    "solar wind": "a stream of charged particles flowing outward from the Sun",
    "coronal mass ejection": "a large release of plasma and magnetic field from the Sun's corona",
    "corona": "the Sun's outer atmosphere",
    "photosphere": "the visible surface of the Sun",
    "perihelion": "the point in an orbit closest to the Sun",
    "aphelion": "the point in an orbit farthest from the Sun",
    "occultation": "when one object passes in front of another and hides it",
    "conjunction": "when two objects appear close together in the sky",
    "opposition": "when a planet is opposite the Sun in our sky, making it bright and well placed",
    "magnitude": "a measure of how bright an object appears",
    "astronomical unit": "the average Earth-Sun distance, about 150 million kilometres",
    "kuiper belt": "a region of icy bodies beyond Neptune",
    "oort cloud": "a distant shell of icy bodies surrounding the Solar System",
    "asteroid": "a rocky object orbiting the Sun, mostly between Mars and Jupiter",
    "comet": "an icy body that releases gas and dust as it approaches the Sun",
    "dwarf planet": "a round body orbiting the Sun that has not cleared its orbital neighbourhood",
    "habitable zone": "the range of orbits where liquid water could exist on a planet's surface",
    "biosignature": "a chemical signal that could indicate life",
    "protoplanetary disk": "a disk of gas and dust around a young star where planets can form",
    "stellar nursery": "a region of gas and dust where new stars are being born",
    "tidal locking": "when one side of a body always faces the object it orbits",
    "rogue planet": "a planet that drifts through space without orbiting a star",
    "cryovolcano": "an icy volcano that erupts water, ammonia, or methane instead of rock",
    "albedo": "how much light a surface reflects",
    "heliosphere": "the bubble of space influenced by the Sun's magnetic field and solar wind",
    "magnetosphere": "the region around a planet where its magnetic field dominates",
}

_NO_PLURAL = frozenset(
    {
        "redshift",
        "spectroscopy",
        "gravitational lensing",
        "dark matter",
        "dark energy",
        "cosmic microwave background",
        "solar wind",
        "corona",
        "photosphere",
        "kuiper belt",
        "oort cloud",
        "habitable zone",
        "biosignature",
        "tidal locking",
        "albedo",
        "heliosphere",
        "magnetosphere",
    }
)


def _surface_forms(term: str) -> set[str]:
    forms = {term}
    if term in _NO_PLURAL:
        return forms
    if term.endswith("y") and not term.endswith(("ay", "ey", "oy", "uy")):
        forms.add(term[:-1] + "ies")
    elif term.endswith(("s", "x", "z", "ch", "sh")):
        forms.add(term + "es")
    else:
        forms.add(term + "s")
    if term.endswith("a"):
        forms.add(term + "e")
    return forms


_SURFACES: dict[str, str] = {}
for _term in GLOSSARY:
    for _form in _surface_forms(_term):
        _SURFACES[_form.lower()] = _term

_PATTERN = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(form) for form in sorted(_SURFACES, key=len, reverse=True)) + r")(?!\w)",
    re.IGNORECASE,
)


def _render(text: str | None, *, mode: str) -> Markup:
    if not text:
        return Markup("")

    def esc(value: str) -> str:
        return value if mode == "text" else str(escape(value))

    parts: list[str] = []
    last = 0
    seen: set[str] = set()

    for match in _PATTERN.finditer(text):
        parts.append(esc(text[last : match.start()]))
        surface = match.group(0)
        key = _SURFACES[surface.lower()]
        if key in seen:
            parts.append(esc(surface))
        else:
            seen.add(key)
            definition = GLOSSARY[key]
            if mode == "email":
                parts.append(
                    f'{esc(surface)} <span style="color:#6b7280;">({esc(definition)})</span>'
                )
            elif mode == "text":
                parts.append(f"{surface} ({definition})")
            else:
                parts.append(
                    f'<abbr class="glossary-term" title="{esc(definition)}">{esc(surface)}</abbr>'
                )
        last = match.end()

    parts.append(esc(text[last:]))
    return Markup("".join(parts))


def glossify_web(text: str | None) -> Markup:
    """Escape text and add tooltips for first occurrences of glossary terms."""
    return _render(text, mode="web")


def glossify_email(text: str | None) -> Markup:
    """Escape text and add inline parenthetical definitions on first use."""
    return _render(text, mode="email")


def glossify_text(text: str | None) -> str:
    """Plain-text version of :func:`glossify_email`."""
    return str(_render(text, mode="text"))


def terms_in(text: str | None) -> list[str]:
    """Return canonical glossary terms present in ``text``, in first-use order."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in _PATTERN.finditer(text):
        key = _SURFACES[match.group(0).lower()]
        if key not in seen:
            seen.add(key)
            found.append(key)
    return found
