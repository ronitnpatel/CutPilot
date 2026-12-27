"""CPU-only routing, source-time evidence and rank fusion for Auto search."""

import re
from dataclasses import asdict, dataclass
from itertools import product

from .selection import embed

MODALITIES = ("transcript", "visual", "audio")
TOLERANCE = 8.0

# Prefer explicit actions over object words: "talk about a keyboard" is speech.
SPEECH = re.compile(
    r"\b(?:says?|said|saying|speak(?:s|ing)?|talk\w*|discuss\w*|explain\w*|"
    r"describ\w*|mention\w*|tell\w*|ask\w*|answer\w*|compar\w*|"
    r"dialogue|conversation|interview|quote|narrat\w*|voiceover|speech|"
    r"hear about|price|costs?|how much)\b",
    re.IGNORECASE,
)
VISION = re.compile(
    r"\b(?:show(?:s|ing)?(?!\s+me\b)|display\w*|demonstrat\w*|hold\w*|held|"
    r"wear\w*|appear\w*|look\w* like|see|visible|on[ -]?screen|frame|footage|"
    r"image|visual|photo|scene|shot|close[ -]?up|screen|graphic|chart|diagram|"
    r"animation|video of|points? (?:at|to)|lift\w*|picks? up|camera|zoom\w*)\b",
    re.IGNORECASE,
)
OBJECT = re.compile(
    r"\b(?:red|black|white|yellow|green|blue|gray|grey|glowing|striped|dark|"
    r"keyboard|keycaps|headphones|scoreboard|logo|glasses|parachute|"
    r"background|foreground|beside|behind|crossing|in front of)\b",
    re.IGNORECASE,
)
AUDIO = re.compile(
    r"\b(?:audio|sounds?|volume|loud(?:er|est|ly)?|noise[s]?|cheer\w*|applause|"
    r"laugh\w*|shout\w*|yell(?:s|ed|ing)?|react(?:s|ed|ing|ions?)?|gasps?|"
    r"burst of (?:energy|excitement))\b",
    re.IGNORECASE,
)
REACTION = re.compile(
    r"\b(?:react\w*|laugh\w*|gasps?|cheer\w*|shout\w*)\b", re.IGNORECASE
)
CLAUSES = re.compile(
    r'("[^"]+"|“[^”]+”|\s+(?:while|as|when|during|before|after|then|alongside|and)\s+|[,;]\s*)',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Route:
    modality: str
    query: str

    def __post_init__(self):
        if self.modality not in MODALITIES or not 0 < len(self.query.strip()) <= 600:
            raise ValueError("Invalid modality or search phrase")


def route(prompt):
    if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 600:
        raise ValueError("Expected a search request of 1–600 characters")
    text = (
        re.sub(
            r"^(?:please\s+)?(?:find|show me|give me|look for|locate|extract)\s+"
            r"(?:(?:the )?(?:moment|part|clip)\s+)?(?:(?:where|when)\s+)?",
            "",
            prompt.strip(),
            flags=re.IGNORECASE,
        ).strip(" .?!")
        or prompt.strip()
    )
    queries = dict.fromkeys(MODALITIES, "")
    previous = []
    joiner = ""
    for clause in filter(None, CLAUSES.split(text)):
        if CLAUSES.fullmatch(clause) and not clause.startswith(('"', "“")):
            joiner = clause
            continue
        modes = []
        quoted = clause.startswith(('"', "“"))
        if SPEECH.search(clause) or quoted:
            modes.append("transcript")
        if not quoted and (
            VISION.search(clause) or (not modes and OBJECT.search(clause))
        ):
            modes.append("visual")
        if not quoted and AUDIO.search(clause):
            modes.append("audio")
        if not modes:
            modes = previous or (
                ["visual"]
                if VISION.search(text) or OBJECT.search(text)
                else ["transcript"]
            )
        for mode in modes:
            separator = joiner if mode in previous and joiner else " "
            queries[mode] = (queries[mode] + separator + clause).strip()
        previous = modes
        joiner = ""
    if not any(queries.values()):
        queries["transcript"] = text
    return [Route(mode, query) for mode, query in queries.items() if query]


@dataclass(frozen=True)
class Evidence:
    modality: str
    start: float
    end: float
    score: float
    description: str
    source: str
    image: str | None = None

    def summary(self):
        return {k: v for k, v in asdict(self).items() if k != "image"}


def transcript_hits(parts, query, source):
    if not parts:
        return []
    phrase = (
        re.sub(
            r"^.*?\b(?:explain\w*|talk\w*|discuss\w*|mention\w*|describ\w*|say[s]?)\b\s*(?:about\s+)?",
            "",
            query,
            flags=re.IGNORECASE,
        ).strip()
        or query
    )
    vectors = embed([phrase] + [p.text for p in parts])
    scores = vectors[1:] @ vectors[0]
    terms = set(re.findall(r"\b\w{4,}\b", phrase.lower())) - {
        "where",
        "what",
        "when",
        "that",
        "about",
        "they",
        "with",
        "this",
        "from",
        "does",
        "their",
        "which",
        "there",
        "speaker",
        "most",
        "some",
        "have",
    }
    quotes = re.findall(r'["“]([^"”]+)["”]', phrase.lower())
    hits = []
    for p, score in zip(parts, scores):
        words = set(re.findall(r"\w+", p.text.lower()))
        overlap = len(words & terms) / max(1, len(terms))
        if quotes and not all(q in p.text.lower() for q in quotes):
            continue
        if not quotes and (score < 0.29 or (overlap < 0.3 and score < 0.43)):
            continue
        hits.append(
            Evidence(
                "transcript", p.start, p.end, round(float(score), 4), p.text, source
            )
        )
    return sorted(hits, key=lambda h: -h.score)[:12]


def visual_hits(matches, query, source):
    # CLIP always produces a nearest neighbour, including for absent objects.
    floor = max(0.27, matches[0]["score"] - 0.04) if matches else 0.27
    return [
        Evidence(
            "visual",
            m["time"],
            m["time"],
            m["score"],
            f"CLIP match for “{query}”",
            source,
            m["image"],
        )
        for m in matches
        if m["score"] >= floor
    ]


def audio_hits(rises, query, parts, source):
    times, gains = rises
    hits = []
    for t, gain in zip(times, gains):
        cue = ""
        if REACTION.search(query):
            cue = next(
                (
                    p.text
                    for p in parts
                    if p.start - 2 <= t <= p.end + 2
                    and re.search(
                        r"\b(?:wow|really|amazing|excited|oh|incredible|haha|laugh|no way|sorry)\b|[!]",
                        p.text,
                        re.IGNORECASE,
                    )
                ),
                "",
            )
            if not cue:
                continue
        description = f"Volume rose {gain:.1f} dB above the local median"
        if cue:
            description += f" near “{cue}”"
        hits.append(
            Evidence(
                "audio",
                float(t),
                float(t + 0.5),
                round(float(gain), 2),
                description,
                source,
            )
        )
    # Preserve nearby peaks for alignment even if a louder rise occurs elsewhere.
    distinct = []
    for item in sorted(hits, key=lambda h: -h.score):
        if all(abs(item.start - other.start) >= 2 for other in distinct):
            distinct.append(item)
        if len(distinct) >= 120:
            break
    return distinct


@dataclass(frozen=True)
class Moment:
    items: tuple[Evidence, ...]
    ranks: tuple[int, ...]
    gap: float
    score: float
    support: Evidence | None = None

    @property
    def anchor(self):
        return next((e.start for e in self.items if e.modality == "visual"), None)

    def contains(self, cut):
        return all(
            cut.start <= e.start < cut.end and e.end <= cut.end for e in self.items
        )

    def summary(self):
        return {
            "score": self.score,
            "gap": self.gap,
            "ranks": self.ranks,
            "evidence": [e.summary() for e in self.items],
            **({"support": self.support.summary()} if self.support else {}),
        }


def fuse(groups, supporting_audio=()):
    """Only full coverage is eligible. Raw scores never cross modality boundaries."""
    moments = []
    if not groups or not all(groups):
        return moments
    for combo in product(*(enumerate(group, 1) for group in groups)):
        ranks, items = zip(*combo)
        gap = max(0, max(e.start for e in items) - min(e.end for e in items))
        if gap > TOLERANCE or len({e.source for e in items}) != 1:
            continue
        quality = sum(2 / (rank + 1) for rank in ranks) / len(ranks)
        score = (
            quality
            if len(items) == 1
            else 0.75 * quality + 0.25 * (1 - gap / TOLERANCE)
        )
        # A bonus can break close ties. Keep support inside the required span
        # so it never narrows the set of eligible cuts or hides a missing hit.
        first, last = min(e.start for e in items), max(e.end for e in items)
        support = next(
            (
                e
                for e in supporting_audio
                if e.source == items[0].source
                and e.modality == "audio"
                and first <= e.start
                and e.end <= last
            ),
            None,
        )
        if support:
            score += 0.05 * (1 - score)
        moments.append(Moment(items, ranks, round(gap, 3), round(score, 4), support))
    return sorted(moments, key=lambda m: -m.score)
