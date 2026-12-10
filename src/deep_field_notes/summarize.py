"""Offline extractive summaries and a plain-language "why it matters" line."""

from __future__ import annotations

import re
import zlib
from collections import Counter

from .text import clean_text, ends_sentence, is_metadata_sentence, is_quote_only

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘(])")
_WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z'\u2019-]{2,}")

_ABBREVIATIONS = (
    "U.S.",
    "U.K.",
    "E.U.",
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Prof.",
    "Sr.",
    "Jr.",
    "Inc.",
    "Ltd.",
    "Corp.",
    "Co.",
    "No.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "a.m.",
    "p.m.",
    "St.",
    "Mt.",
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "Jun.",
    "Jul.",
    "Aug.",
    "Sep.",
    "Sept.",
    "Oct.",
    "Nov.",
    "Dec.",
)

_STOPWORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be because
    been before being below between both but by can could did do does doing down
    during each few for from further had has have having he her here hers herself
    him himself his how i if in into is it its itself just me more most my myself
    no nor not now of off on once only or other our ours ourselves out over own
    same she should so some such than that the their theirs them themselves then
    there these they this those through to too under until up very was we were
    what when where which while who whom why will with would you your yours
    yourself yourselves said says say one two new may might must us get got make
    made many much per via
    """.split()
)

# Only forward-looking or significance-bearing phrases qualify a sentence as a
# "why it matters" line. Bare "first" and "will" produced too many false hits.
_IMPACT_MARKERS = (
    "could change",
    "could allow",
    "could help",
    "could explain",
    "could reveal",
    "may explain",
    "might explain",
    "may help",
    "will help",
    "will allow",
    "paves the way",
    "opens the door",
    "suggests that",
    "reveals how",
    "reveals that",
    "means that",
    "for the first time",
    "is expected to",
    "are expected to",
    "risk",
    "threat",
    "promises",
    "breakthrough",
    "unprecedented",
)

# Subtopic-aware fallbacks. The old three-line table repeated the same sentence
# across unrelated stories; these rules at least speak to the story in hand.
_WHY_RULES: dict[str, tuple[tuple[re.Pattern[str], tuple[str, ...]], ...]] = {
    "spaceflight": (
        (
            re.compile(
                r"\b(heat shields?|re-?entr(?:y|ies)|ablation|thermal protection)\b",
                re.IGNORECASE,
            ),
            (
                "Reentry is the part of a mission where every system has to work at once.",
                "Heat shields are unglamorous until the day they are the whole mission.",
            ),
        ),
        (
            re.compile(r"\b(moon|lunar|regolith|isru|artemis)\b", re.IGNORECASE),
            (
                "If this works at scale, the Moon becomes less a place to visit and more a place to work from.",
                "Lunar operations are still mostly prototypes; each success lowers the cost of the next step.",
                "The Moon is the nearest place to learn how to live off the land, and this is a piece of that.",
            ),
        ),
        (
            re.compile(r"\b(mars|rovers?|curiosity|perseverance)\b", re.IGNORECASE),
            (
                "Every sol of rover data makes the next Mars mission a little less of a guess.",
                "Mars is a long game, and this is the kind of slow, cumulative progress that wins it.",
            ),
        ),
        (
            re.compile(
                r"\b(retires?|retirement|steps down|stepping down)\b",
                re.IGNORECASE,
            ),
            (
                "Space agencies run on people as much as hardware; leadership changes shape what gets built next.",
                "Institutional knowledge is a real part of mission risk.",
            ),
        ),
        (
            re.compile(
                r"\b(space stations?|iss|spacewalks?|crews?|astronauts?|orion|human spaceflight)\b",
                re.IGNORECASE,
            ),
            (
                "Crewed spaceflight is built out of exactly this kind of unglamorous, incremental work.",
                "Keeping people alive and productive in orbit is still the hardest routine job in space.",
            ),
        ),
        (
            re.compile(
                r"\b(engines?|propulsion|rockets?|launch(?:es|ed)?|spacex|starship|ariane)\b",
                re.IGNORECASE,
            ),
            (
                "Cheaper, more reliable access to orbit is the lever behind almost everything else in space.",
                "Propulsion is where ambitious mission plans meet physics and budgets.",
            ),
        ),
        (
            re.compile(
                r"\b(satellites?|military|treat(?:y|ies)|polic(?:y|ies)|agreements?|un)\b",
                re.IGNORECASE,
            ),
            (
                "Rules about who does what in orbit are what keep space from becoming a free-for-all.",
                "Transparency in orbit is cheap; losing it makes every close call harder to read.",
            ),
        ),
        (
            re.compile(
                r"\b(spacecraft|cargo|docking|payloads?|resupply)\b", re.IGNORECASE
            ),
            (
                "The unglamorous logistics of getting things to orbit is what makes the science possible.",
                "Every successful delivery is one less single point of failure for the mission.",
            ),
        ),
        (
            re.compile(
                r"\b(mercury|venus|jupiter|saturn|bepi-colombo|probes?|flybys?)\b",
                re.IGNORECASE,
            ),
            (
                "Planetary missions turn distant worlds into places we can actually study.",
                "Flybys and orbiters are how a point of light becomes a landscape.",
            ),
        ),
    ),
    "astronomy": (
        (
            re.compile(r"\b(meteors?|showers?|comets?)\b", re.IGNORECASE),
            (
                "No telescope required: just a dark sky and a little patience.",
                "Meteor showers are the most democratic astronomy there is.",
            ),
        ),
        (
            re.compile(
                r"\b(eclipses?|conjunctions?|opposition|occultations?|supermoon|full moon)\b",
                re.IGNORECASE,
            ),
            (
                "Sky events are the easiest on-ramp to astronomy: they run on a schedule and need no equipment.",
                "A good sky event turns the whole sky into a shared appointment.",
            ),
        ),
        (
            re.compile(
                r"\b(stargazing|night sky|winter sky|summer sky|constellations?|naked eye|visible)\b",
                re.IGNORECASE,
            ),
            (
                "Knowing what is overhead turns a random scattering of light into a map.",
                "The night sky rewards the habit of looking up more than any piece of gear.",
            ),
        ),
        (
            re.compile(
                r"\b(telescopes?|observator(?:y|ies)|astrophotography|images?)\b",
                re.IGNORECASE,
            ),
            (
                "Better images are how most of us get to see places we will never visit.",
                "A good picture is often the shortest path from data to wonder.",
            ),
        ),
    ),
    "astrophysics": (
        (
            re.compile(
                r"\b(tardigrades?|water bears?|astrobiology|habitability|"
                r"life beyond earth|search for life|habitats?)\b",
                re.IGNORECASE,
            ),
            (
                "The search for life elsewhere starts with understanding the limits of life here.",
                "Astrobiology is as much about Earth's extremes as it is about distant worlds.",
            ),
        ),
        (
            re.compile(
                r"\b(europa|icy moons?|ocean worlds?|subsurface oceans?)\b",
                re.IGNORECASE,
            ),
            (
                "Ocean worlds are among the most promising places to look for life beyond Earth.",
                "A buried ocean is a place where life could persist without sunlight.",
            ),
        ),
        (
            re.compile(
                r"\b(exoplanets?|hot jupiters?|biosignatures?)\b",
                re.IGNORECASE,
            ),
            (
                "Every world we can characterise is a data point in the search for planets like ours.",
                "The more exoplanets we can compare, the less special, and more interesting, Earth looks.",
            ),
        ),
        (
            re.compile(
                r"\b(black holes?|neutron stars?|pulsars?|magnetars?|quasars?)\b",
                re.IGNORECASE,
            ),
            (
                "Extreme objects are natural laboratories for physics we cannot reproduce on Earth.",
                "The strangest objects in the sky are often the cleanest tests of our theories.",
            ),
        ),
        (
            re.compile(
                r"\b(space telescopes?|observator(?:y|ies)|instruments?|imagers?|optics)\b",
                re.IGNORECASE,
            ),
            (
                "Every improvement in telescope optics widens the range of the universe we can see clearly.",
                "Instruments are where big science questions turn into actual measurements.",
            ),
        ),
        (
            re.compile(
                r"\b(galax(?:y|ies)|milky way|cosmic|universe|cosmology|big bang|expansion)\b",
                re.IGNORECASE,
            ),
            (
                "Stories like this are how the map of the universe gets redrawn, one measurement at a time.",
                "Cosmology advances by finding the cases that do not fit the tidy picture.",
            ),
        ),
        (
            re.compile(
                r"\b(supernov(?:a|ae|as)|star formation|stellar|nebul(?:a|ae)|white dwarfs?)\b",
                re.IGNORECASE,
            ),
            (
                "Stars live and die on schedules that set the chemistry of everything around them.",
                "The elements in planets, and in us, were assembled in places like this.",
            ),
        ),
        (
            re.compile(
                r"\b(mercury|venus|planetary|mantles?|impacts?|solar system|asteroids?)\b",
                re.IGNORECASE,
            ),
            (
                "The inner solar system's scars are a record of how planets, including ours, were assembled.",
                "Planetary science is forensic: we reconstruct violent events from what is left behind.",
            ),
        ),
        (
            re.compile(
                r"\b(sun|solar|sunspots?|flares?|coronal mass ejections?|space weather)\b",
                re.IGNORECASE,
            ),
            (
                "The Sun is the one star we can study up close, and its moods affect everything in orbit.",
                "Solar weather is a practical problem for satellites, power grids, and astronauts.",
            ),
        ),
    ),
}

_FALLBACK_WHY: dict[str, tuple[str, ...]] = {
    "spaceflight": (
        "Another step in the long push to make spaceflight more capable, safer, and more routine.",
        "Spaceflight advances through unglamorous milestones like this one.",
        "The practical work of reaching orbit rarely makes headlines, but it is where progress happens.",
    ),
    "astronomy": (
        "A good excuse to look up, and a reminder that the night sky is still full of surprises.",
        "Astronomy is one of the few sciences you can do from your own backyard.",
        "What is visible tonight is a reminder that the sky changes, even if slowly.",
    ),
    "astrophysics": (
        "A small piece of a much bigger effort to understand how the universe works.",
        "The universe is stranger than our models, and stories like this are how the models catch up.",
        "Every new measurement is a chance to find out where our picture is wrong.",
    ),
}


def split_sentences(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if not normalized:
        return []

    # Protect abbreviations and initials so "U.S. Space Force" stays one
    # sentence instead of splitting after "U.S.".
    protected = normalized
    for abbreviation in sorted(_ABBREVIATIONS, key=len, reverse=True):
        protected = protected.replace(abbreviation, abbreviation.replace(".", "\u2024"))
    protected = re.sub(
        r"\b([A-Z])\.",
        lambda match: match.group(1) + "\u2024",
        protected,
    )

    parts = _SENTENCE_SPLIT.split(protected)
    return [
        part.replace("\u2024", ".").strip()
        for part in parts
        if part.strip()
    ]


def _usable_sentences(sentences: list[str]) -> list[str]:
    usable = [
        sentence
        for sentence in sentences
        if len(sentence) >= 40
        and not is_metadata_sentence(sentence)
        and not is_quote_only(sentence)
    ]
    usable = usable or sentences

    # Feeds often truncate the final sentence mid-word ("...traveling beyond").
    # Drop that fragment when at least one complete sentence remains.
    if len(usable) > 1 and not ends_sentence(usable[-1]):
        usable = usable[:-1]
    return usable


def _pick_why(sentences: list[str]) -> str | None:
    best: str | None = None
    best_score = 0
    for sentence in sentences:
        if not (50 <= len(sentence) <= 320):
            continue
        if not ends_sentence(sentence):
            continue
        lowered = sentence.lower()
        score = sum(1 for marker in _IMPACT_MARKERS if marker in lowered)
        if score > best_score:
            best = sentence
            best_score = score
    return best


def _variant(options: tuple[str, ...], seed: str, avoid: set[str] | None = None) -> str:
    if not options:
        return ""
    start = zlib.crc32((seed or "").encode("utf-8")) % len(options)
    for offset in range(len(options)):
        candidate = options[(start + offset) % len(options)]
        if avoid is None or candidate not in avoid:
            return candidate
    return options[start]


def why_for(
    title: str,
    topic: str,
    text: str = "",
    *,
    avoid: set[str] | None = None,
) -> str:
    """Return a deterministic, topic-aware "why it matters" line.

    ``avoid`` lets the edition builder prefer a different wording when another
    story already used this one.
    """
    haystack = f"{title or ''} {text or ''}"
    for pattern, options in _WHY_RULES.get(topic, ()):
        if pattern.search(haystack):
            return _variant(options, title, avoid)
    return _variant(
        _FALLBACK_WHY.get(topic, _FALLBACK_WHY["astrophysics"]), title, avoid
    )


class ExtractiveSummarizer:
    """Pick the sentences with the highest average word frequency."""

    def summarize(self, text: str, max_sentences: int = 3) -> str:
        cleaned = clean_text(text)
        sentences = split_sentences(cleaned)
        if not sentences:
            return ""

        sentences = [s for s in sentences if not is_metadata_sentence(s)]
        if not sentences:
            return ""

        candidates = _usable_sentences(sentences)
        proper = [s for s in candidates if ends_sentence(s)]
        if len(proper) >= 2:
            candidates = proper

        if len(candidates) <= max_sentences:
            return " ".join(candidates)

        frequencies = Counter(
            word for word in _WORD_RE.findall(cleaned.lower()) if word not in _STOPWORDS
        )
        top = max(frequencies.values()) if frequencies else 1

        scores: list[tuple[int, float]] = []
        for index, sentence in enumerate(candidates):
            words = [
                word
                for word in _WORD_RE.findall(sentence.lower())
                if word not in _STOPWORDS
            ]
            base = (
                sum(frequencies[word] / top for word in words if word in frequencies)
                / len(words)
                if words
                else 0.0
            )
            position_bonus = 0.15 if index == 0 else 0.08 if index == 1 else 0.0
            fragment_penalty = 0.0 if ends_sentence(sentence) else 0.5
            scores.append((index, base + position_bonus - fragment_penalty))

        ranked = sorted(scores, key=lambda item: item[1], reverse=True)[:max_sentences]
        keep = sorted(index for index, _ in ranked)
        return " ".join(candidates[index] for index in keep)


def summarize_and_why(
    text: str,
    topic: str,
    *,
    title: str = "",
    max_sentences: int = 3,
    summarizer: ExtractiveSummarizer | None = None,
    avoid_why: set[str] | None = None,
) -> tuple[str, str]:
    """Return ``(summary, why_it_matters)`` for a story."""
    cleaned = clean_text(text)
    summarizer = summarizer or ExtractiveSummarizer()
    summary = summarizer.summarize(cleaned, max_sentences=max_sentences)

    summary_sentences = set(split_sentences(summary))
    remaining = [
        sentence
        for sentence in split_sentences(cleaned)
        if sentence not in summary_sentences
        and not is_metadata_sentence(sentence)
        and not is_quote_only(sentence)
    ]
    why = _pick_why(remaining) or why_for(
        title, topic, summary, avoid=avoid_why
    )
    return summary, why
