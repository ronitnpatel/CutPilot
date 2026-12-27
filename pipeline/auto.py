"""Bounded Auto search and evidence-constrained editing."""

from dataclasses import asdict

from . import agents, context, vision
from .multimodal import (
    REACTION,
    TOLERANCE,
    audio_hits,
    fuse,
    transcript_hits,
    visual_hits,
)
from .selection import Passage, clean, distinct, sentences, title_for, windows
from .tools import SEARCH, Call, Result, Tools


def eligible_cuts(moment, options, selected, bounds, duration, parts):
    low, high = bounds
    first = min(e.start for e in moment.items)
    last = max(e.end for e in moment.items)
    length = min(duration, (low + high) / 2)
    if length < low or last - first > high:
        return {}, None
    # Keep some lead-in and tail on each side whenever the source permits.
    start = max(0, min((first + last - length) / 2, duration - length))
    valid = {
        k: p
        for k, p in options.items()
        if moment.contains(p)
        and distinct(p, selected)
        and (
            moment.anchor is None
            or (
                p.start <= moment.anchor - min(2, moment.anchor / 2)
                and p.end >= moment.anchor + min(2, (duration - moment.anchor) / 2)
            )
        )
    }
    if not valid and all(e.modality != "transcript" for e in moment.items):
        text = " ".join(
            p.text for p in parts if start <= p.start and p.end <= start + length
        )
        timed = Passage(round(start, 3), round(start + length, 3), text)
        if moment.contains(timed) and distinct(timed, selected):
            valid["timed"] = timed
    base = min(
        valid.values(),
        key=lambda p: abs(p.start - start) + abs(p.end - start - length),
        default=None,
    )
    return valid, base


def select(model, moments, parts, duration, job, emit, tools=None):
    options = windows(parts, duration, job["bounds"])
    approved, selected, locked = [], [], {}
    # Suppress alternate combinations for the same scene before asking Scout.
    pool = []
    for moment in moments:
        if any(abs(m.items[0].start - moment.items[0].start) < 10 for m in pool):
            continue
        if eligible_cuts(moment, options, [], job["bounds"], duration, parts)[1]:
            pool.append(moment)
        if len(pool) >= job["count"] + 3:
            break

    offline = False
    candidate = 0
    while pool and len(approved) < job["count"]:
        candidate += 1
        emit(
            "Orchestrator",
            "Scout",
            f"Comparing {min(4, len(pool))} distinct moments with complete evidence."
            if len(pool) > 1
            else "One eligible moment has all requested evidence.",
            candidate,
        )
        choice = "1"
        if len(pool) > 1 and not offline:
            choices = {str(i): m.summary() for i, m in enumerate(pool[:4], 1)}
            try:
                choice = model.choose(
                    "Scout",
                    "Select the strongest evidence for the request. Prefer the top fused score when equally relevant. "
                    "Visual matches are predictions. Volume rises cannot identify a sound.",
                    {"request": job["prompt"], "moments": choices},
                    choices,
                )
            except agents.AgentUnavailable as exc:
                offline = True
                emit(
                    "Orchestrator",
                    "Scout",
                    f"{exc} Using rank order.",
                    candidate,
                    kind="unavailable",
                )
        moment = pool.pop(int(choice) - 1)
        valid, base = eligible_cuts(
            moment, options, selected, job["bounds"], duration, parts
        )
        if not base:
            continue
        emit(
            "Scout",
            "Editor",
            (
                "Keep the matched evidence. "
                if len(moment.items) == 1
                else f"Keep all {len(moment.items)} evidence points. "
            )
            + (
                "Using source timing because no continuous speech window fits."
                if "timed" in valid
                else (
                    "One sentence window contains the evidence."
                    if len(valid) == 1
                    else f"{len(valid)} sentence windows contain the evidence."
                )
            ),
            candidate,
            base,
            "selected",
            moment=moment.summary(),
        )
        cut = base
        if not offline:
            try:
                cut = agents.edit_and_review(
                    model,
                    parts,
                    valid,
                    base,
                    selected,
                    job["prompt"],
                    candidate,
                    emit,
                    moment.anchor,
                    moment.summary(),
                    tools,
                )
            except agents.AgentUnavailable as exc:
                offline = True
                emit(
                    "Orchestrator",
                    "Orchestrator",
                    str(exc),
                    candidate,
                    kind="unavailable",
                )
        if offline:
            emit(
                "Orchestrator",
                "Render",
                "Model unavailable. Using an evidence-checked cut without AI approval.",
                candidate,
                base,
                "rules",
            )
        if cut is None:
            continue
        if (
            not moment.contains(cut)
            or not distinct(cut, selected)
            or not (
                job["bounds"][0] - 1e-6
                <= cut.end - cut.start
                <= job["bounds"][1] + 1e-6
            )
        ):
            emit(
                "Orchestrator",
                "Scout",
                "Cut failed timing or evidence checks.",
                candidate,
                kind="failed",
            )
            continue
        title = title_for(cut.text) if cut.text else job["prompt"][:90]
        selected.append((cut, title))
        approved.append((cut, title, candidate))
        locked[candidate] = moment
        pool = [
            m
            for m in pool
            if eligible_cuts(m, options, selected, job["bounds"], duration, parts)[1]
        ]
    return approved, locked, offline


def followups(model, prompt, match, expansion, optional, emit):
    """Bind plan IDs to grounded arguments. The model cannot alter required calls."""
    origin = f"Scout · {model.name}"
    audio = Call("analyze_audio", "Volume rises inside the matched moment", origin)
    if not expansion:
        return [Call(audio.name, audio.argument, "Fallback")] if optional else []
    related = Call("expand_transcript", expansion.related, origin)
    if not optional:
        return [Call(related.name, related.argument, "Guided search")]
    plans = {
        "1": "expand_transcript for related words",
        "2": "analyze_audio for volume rises",
        "3": "both for comparisons or dramatic claims",
        "4": "finish without extra tools",
    }
    allowed = {"1": [related], "2": [audio], "3": [related, audio], "4": []}
    try:
        decision = model.choose(
            "Scout",
            "Select one plan ID. Use both tools for comparisons or dramatic claims where emphasis might help. Use related words alone for a general explanation. Choose volume alone for emphasis on a specific phrase. If no tools would help, finish. Frame search already runs.",
            {"request": prompt, "top_match": match.description[:240], "plans": plans},
            plans,
        )
        if not isinstance(decision, str) or decision not in allowed:
            raise agents.AgentUnavailable("Invalid tool plan.")
    except agents.AgentUnavailable as exc:
        emit(
            "Scout",
            "Orchestrator",
            f"{exc} Using the default guided searches.",
            kind="tool_fallback",
        )
        return [Call(c.name, c.argument, "Fallback") for c in (related, audio)]
    emit(
        "Scout",
        "Orchestrator",
        f"{model.name} chose {plans[decision]}.",
        kind="tool_plan",
        options=plans,
        decision=decision,
    )
    return allowed[decision]


def retrieve(
    job, ffmpeg, source, duration, speech, progress, emit, send, model, tools=None
):
    tools = tools or Tools(emit)
    routes, guided = context.search_routes(job["prompt"])
    queries = {r.modality: r.query for r in routes}
    optional = guided and "audio" not in queries
    required = list(queries)
    if optional:
        queries["audio"] = "Volume rises inside the matched moment"
    report = {
        "routes": [asdict(r) for r in routes]
        + (
            [{"modality": "audio", "query": queries["audio"], "optional": True}]
            if optional
            else []
        ),
        "groups": {},
        "tolerance": TOLERANCE,
        "duration": duration,
        "workers": tools.workers,
    }
    send(retrieval=report)
    emit(
        "Orchestrator",
        "Scout",
        "Auto selected "
        + " + ".join(required)
        + (" with optional audio support." if optional else "."),
        kind="route",
    )
    words, parts = [], []
    results = {}
    plan = None
    reaction = bool(REACTION.search(queries.get("audio", "")))
    # Avoid loading Whisper and CLIP together on a cold source. A cached
    # transcript + frame index needs only MiniLM and the CLIP query/rerank path.
    if (
        not guided
        and "visual" in queries
        and ("transcript" in queries or reaction)
        and tools.workers > 1
        and (
            not source.with_name("words.json").exists()
            or not source.with_name(vision.INDEX).exists()
        )
    ):
        tools.workers = 1
        report["workers"] = 1
        send(retrieval=report)
        emit(
            "Orchestrator",
            "Scout",
            "Using one worker while building the speech or frame cache to limit memory.",
            kind="sequential",
        )

    def prepare_speech():
        nonlocal words, parts
        words = clean(speech(ffmpeg, source, None), duration)
        parts = sentences(words)

    def transcript(query):
        prepare_speech()
        return Result(transcript_hits(parts, query, job["id"]))

    def audio(query):
        if reaction and "transcript" not in queries:
            prepare_speech()
        return Result(
            audio_hits(
                agents.audio_rises(ffmpeg, source),
                query,
                parts if reaction else [],
                job["id"],
            )
        )

    def frames(query):
        kwargs = {}
        if guided:
            kwargs["ranges"] = [
                (h.start - TOLERANCE, h.end + TOLERANCE)
                for h in results["transcript"].hits[:5]
            ]
            kwargs["alternatives"] = [plan.visual] if plan else []
        data = vision.search(ffmpeg, source, duration, query, progress, **kwargs)
        return Result(
            visual_hits(data["matches"], query, job["id"]),
            data["frames"],
            data.get("guidedFrames"),
        )

    handlers = {
        "search_transcript": transcript,
        "search_visual_frames": frames,
        "analyze_audio": audio,
    }

    def collect(calls):
        completed = tools.batch(calls, handlers)
        # Preserve route order regardless of which worker finished first.
        for call in calls:
            result = completed[call.name]
            mode = SEARCH[call.name]
            if result.error:
                report.setdefault("errors", {})[call.name] = result.error
                if call.name == "expand_transcript":
                    continue  # Preserve literal matches on optional refinement failure.
            results[mode] = result
            if result.frames is not None:
                report["frames"] = result.frames
            if result.guided is not None:
                report["guidedFrames"] = result.guided

    # A reaction needs dialogue cues. Only one branch reads or creates words.json.
    initial = []
    if "transcript" in queries:
        initial.append(Call("search_transcript", queries["transcript"]))
    if "visual" in queries and not guided:
        initial.append(Call("search_visual_frames", queries["visual"]))
    deferred_audio = reaction and "transcript" in queries
    if "audio" in required and not deferred_audio:
        initial.append(Call("analyze_audio", queries["audio"]))
    collect(initial)
    pending = []
    seeds = results["transcript"].hits if "transcript" in results else []
    if guided and seeds:
        emit(
            "Orchestrator",
            "Scout",
            f"Planning follow-up searches with {model.name} from {len(seeds)} speech matches.",
            kind="planning",
        )
        try:
            plan = context.expand(
                model,
                job["prompt"],
                queries["transcript"],
                context.examples(parts, seeds),
            )
        except agents.AgentUnavailable as exc:
            emit(
                "Scout",
                "Orchestrator",
                f"{exc} Keeping the original subject.",
                kind="literal",
            )
        if plan:
            report["expansion"] = asdict(plan)
            send(retrieval=report)
            emit(
                "Orchestrator",
                "Scout",
                "Generated search phrases from the request and dialogue.",
                kind="expanded",
            )
        extra = followups(model, job["prompt"], seeds[0], plan, optional, emit)
        for call in extra:
            if call.name == "expand_transcript":
                handlers[call.name] = lambda terms: Result(
                    context.expand_speech(
                        parts,
                        seeds,
                        context.Expansion(plan.topic, terms, plan.visual),
                        job["id"],
                    )
                )
                collect([call])
            else:
                pending.append(call)
        if optional and not pending:
            report["declined"] = ["audio"]
        pending.insert(
            0, Call("search_visual_frames", queries["visual"], "Guided search")
        )
        emit(
            "Orchestrator",
            "Scout",
            f"Checking frames within {TOLERANCE:g}s of matching speech.",
            kind="guided",
        )
    if deferred_audio and parts:
        pending.append(Call("analyze_audio", queries["audio"]))
    collect(pending)
    report["skipped"] = [mode for mode in queries if mode not in results]
    for mode in queries:
        result = results.get(mode, Result())
        report["groups"][mode] = [asdict(h) for h in result.hits]
        send(retrieval=report)
        if mode in report.get("declined", []):
            message = "Scout skipped optional audio."
        elif mode not in results:
            message = f"Skipped {mode} because required evidence is missing."
        elif result.error:
            message = f"{mode.capitalize()} unavailable. {result.error}"
        else:
            message = f"Kept {len(result.hits)} {mode} " + (
                "match." if len(result.hits) == 1 else "matches."
            )
            if mode == "audio":
                message += " Energy rises are cues only. Sound types are unverified."
        emit(
            "Scout",
            "Orchestrator",
            message,
            kind="retrieved",
            modality=mode,
            unavailable=bool(result.error),
        )
    groups = [results.get(mode, Result()).hits for mode in required]
    support = results["audio"].hits if optional and "audio" in results else []
    moments = fuse(groups, support)
    missing = [
        r.modality
        for r, group in zip(routes, groups)
        if not group and r.modality not in report.get("skipped", [])
    ]
    note = ""
    unavailable = [m for m in required if m in results and results[m].error]
    if unavailable:
        note = (
            "Required search unavailable ("
            + ", ".join(unavailable)
            + "). Check the tool details and retry."
        )
    elif missing:
        note = (
            "No strong "
            + " or ".join(missing)
            + " evidence. Try another description or a single search mode."
        )
    elif not moments:
        note = f"The evidence is more than {TOLERANCE:g}s apart. No combined clip was made."
    report["matches"] = len(moments)
    if moments:
        report["best"] = moments[0].summary()
    send(retrieval=report)
    emit(
        "Orchestrator",
        "Scout",
        note
        or (
            f"Aligned within {TOLERANCE:g}s. Scored using 75% rank and 25% proximity."
            + (" Optional volume rises can break close ties." if support else "")
            if len(routes) > 1
            else f"Ranked by {routes[0].modality} score."
        ),
        kind="ranked",
    )
    engine = "Local · " + " + ".join(
        {"transcript": "MiniLM", "visual": "CLIP", "audio": "RMS"}[m]
        for m in queries
        if m in results and not results[m].error
    )
    if not any(not result.error for result in results.values()):
        engine = "Local · search unavailable"
    send(engine=engine)
    return moments, words, parts, report, engine, note


def run_auto(job, ffmpeg, source, duration, speech, progress, emit, send):
    model = agents.Model(job.get("count", 1))
    # One optional Scout plan and one context lookup round per requested clip.
    model.remaining += 1 + job.get("count", 1)
    tools = Tools(emit)
    moments, words, parts, report, engine, note = retrieve(
        job, ffmpeg, source, duration, speech, progress, emit, send, model, tools
    )
    if not moments:
        return [], {}, words, report, engine, note
    if not words and "transcript" not in report["groups"] and job["subtitles"]:
        progress("Preparing captions and editing context")
        anchor = moments[0].items[0].start if job["count"] == 1 else None
        words = clean(speech(ffmpeg, source, anchor), duration)
        parts = sentences(words)
        # A partial transcript must never caption a different, distant match.
        if anchor is not None and not source.with_name("words.json").exists():
            moments = [m for m in moments if abs(m.items[0].start - anchor) <= 10]
    picks, locked, offline = select(model, moments, parts, duration, job, emit, tools)
    if not picks:
        note = "No eligible cut passed the duration, evidence and review checks. Try another duration or prompt."
        emit("Orchestrator", "Scout", note, kind="unmatched")
    elif offline:
        engine += " · timing fallback"
    else:
        engine += " + " + model.name
    return picks, locked, words, report, engine, note
