"""Optional local query expansion for broad requests about an illustrated topic."""

import re
from dataclasses import dataclass

from .agents import AgentUnavailable
from .multimodal import TOLERANCE, Route, route, transcript_hits

ILLUSTRATION = re.compile(
    r"\b(?:animations?|animated|visuals?|graphics?|illustrations?|diagrams?|"
    r"visuali[sz]\w*|on[ -]?screen|images?|footage|pictures?|demonstration|"
    r"shows? (?:us |me )?how|illustrat\w*)\b",
    re.IGNORECASE,
)
TOPIC = re.compile(
    r"\b(?:how|why|what|explain\w*|explanation|describ\w*|demonstrat\w*|walk\w* through|"
    r"talk\w*|discuss\w*|compar\w*|illustrat\w*)\b",
    re.IGNORECASE,
)
DETAIL = re.compile(
    r"\b(?:white|black|red|green|blue|yellow|pink|purple|orange|gray|grey|striped|"
    r"holding|wearing|keycaps|logo|chart|graph|table|map|text|close-up|beside|"
    r"(?:animation|diagram|graphic|illustration|image|picture|visual example|footage) (?:of|showing))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Expansion:
    topic: str
    related: str
    visual: str


def terms(text):
    return set(re.findall(r"[a-z0-9]{3,}", text.lower())) - {
        "the",
        "where",
        "how",
        "what",
        "why",
        "and",
        "when",
        "with",
        "from",
        "for",
        "she",
        "they",
        "find",
        "shows",
        "show",
        "animation",
        "explains",
        "explaining",
        "explanation",
        "visual",
        "using",
        "about",
        "that",
        "this",
        "you",
        "can",
        "her",
        "his",
        "their",
        "example",
        "graphic",
        "diagram",
        "video",
        "most",
        "interesting",
        "screen",
        "talks",
        "talking",
        "while",
        "there",
    }


def needs_context(prompt):
    return bool(
        ILLUSTRATION.search(prompt)
        and TOPIC.search(prompt)
        and not DETAIL.search(prompt)
        and not re.search(r'["“]', prompt)
    )


def literal_topic(query):
    """Keep the user's subject even when Phi-3 is offline or drops a qualifier."""
    text = re.sub(
        r"^.*?\b(?:explain\w*|explanation of|discuss\w*|talk\w* about|describ\w*|show\w*)\s+",
        "",
        query,
        flags=re.IGNORECASE,
    )
    text = re.split(
        r"\s+(?:with|using|in|through|on|alongside)\s+(?:(?:a|an|the|some)\s+)?(?:visual|animation|illustration|graphic|diagram|screen|picture|image)\b",
        text,
        flags=re.IGNORECASE,
    )[0]
    return text.strip(" .?!") or query


def search_routes(prompt):
    routes = route(prompt)
    if not needs_context(prompt):
        return routes, False
    queries = {r.modality: r.query for r in routes}
    subject = literal_topic(queries.get("transcript", queries.get("visual", prompt)))
    form = re.search(
        r"\b(animation|diagram|graphic|illustration|image|picture|footage)\b",
        prompt,
        re.IGNORECASE,
    )
    visual = (form[0].lower() if form else "illustration") + " of " + subject
    return [
        Route("transcript", subject),
        Route("visual", visual[:600]),
        *(r for r in routes if r.modality == "audio"),
    ], True


def examples(parts, seeds):
    """Supply local speech context without revealing timestamps to the planner."""
    nearby = []
    for seed in seeds[:2]:
        index = next(i for i, p in enumerate(parts) if p.start == seed.start)
        for p in (
            parts[index],
            *parts[max(0, index - 1) : index],
            *parts[index + 1 : index + 2],
        ):
            if (
                p.text not in nearby
                and max(seed.start - p.end, p.start - seed.end) <= TOLERANCE
            ):
                nearby.append(p.text[:200])
    return nearby[:4]


def expand_speech(parts, seeds, plan, source):
    # Only promote paraphrases next to a match for the literal user topic.
    nearby = [
        p
        for p in parts
        if any(
            max(seed.start - p.end, p.start - seed.end) <= TOLERANCE
            for seed in seeds[:3]
        )
    ]
    additional = transcript_hits(nearby, plan.topic + ". " + plan.related, source)
    merged = {(h.start, h.end): h for h in seeds}
    for h in additional:
        key = (h.start, h.end)
        if h.score >= 0.43 and (key not in merged or merged[key].score < h.score):
            merged[key] = h
    return sorted(merged.values(), key=lambda h: -h.score)[:12]


def expand(model, prompt, topic, excerpts):
    fields = ("related", "visual")
    schema = {
        "type": "object",
        "properties": {
            key: {"type": "string", "minLength": 1, "maxLength": 120} for key in fields
        },
        "required": list(fields),
        "additionalProperties": False,
    }
    result = model.structured(
        "Scout",
        "Decompose this video request into two English search phrases of 5 to 12 words each. "
        "related: restate the spoken topic using relevant words from the supplied dialogue. "
        "visual: describe a possible diagram or shot illustrating the same topic. "
        "Use the objects and actions from the relevant dialogue only. "
        "Keep the requested format. No invented colors, people, text, or timestamps. "
        "Return just the JSON object.",
        {"request": prompt, "subject": topic, "dialogue": excerpts},
        schema,
        tokens=112,
    )
    if set(result) != set(fields) or any(
        not isinstance(v, str) or not 0 < len(v.strip()) <= 120 or "\n" in v
        for v in result.values()
    ):
        raise AgentUnavailable("Invalid search phrases.")
    plan = Expansion(topic=topic, **{k: v.strip() for k, v in result.items()})
    vocabulary = terms(topic) | terms(" ".join(excerpts))
    if not vocabulary.intersection(terms(plan.visual)) or not vocabulary.intersection(
        terms(plan.related)
    ):
        raise AgentUnavailable("The proposed topic lost the original subject.")
    # Only retain speech terms supported by the request or nearby dialogue.
    keywords = dict.fromkeys(
        w for w in re.findall(r"[a-z0-9]{3,}", plan.related.lower()) if w in vocabulary
    )
    return Expansion(topic, " ".join(keywords), plan.visual)
