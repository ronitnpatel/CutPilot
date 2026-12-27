"""Run from the repository root with python -m evaluation.run."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter, sleep
from urllib.request import urlopen

import av
import imageio_ffmpeg

from pipeline import agents, main, selection, vision
from pipeline.render import refine, render

from .metrics import summarize

DATA = Path(__file__).with_name("dataset.json")
CACHE = Path(".cutpilot/evaluation").resolve()
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
BOUNDS = (30, 60)


def source_file(folder, video):
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / "source.webm"
    path = source if source.exists() else source.with_suffix(".part")
    if path != source:
        for attempt in range(3):
            try:
                with (
                    urlopen(video["url"], timeout=90) as response,
                    path.open("wb") as out,
                ):
                    shutil.copyfileobj(response, out)
                break
            except OSError:
                if attempt == 2:
                    raise
                sleep(2**attempt)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != video["sha256"]:
            raise ValueError(
                f"Unexpected video content in {path}. Check the source and annotations."
            )
    if path != source:
        path.replace(source)
    return source


def elapsed(start):
    return round(perf_counter() - start, 4)


def transcript(source, duration):
    timings = {}
    if not source.with_name("words.json").exists():
        start = perf_counter()
        main.speech(FFMPEG, source, None)
        timings["transcription_s"] = elapsed(start)
    start = perf_counter()
    words = main.speech(FFMPEG, source, None)
    timings["read_s"] = elapsed(start)
    words = selection.clean(words, duration)
    parts = selection.sentences(words)
    return parts, selection.windows(parts, duration, BOUNDS), timings


def interval(p):
    return [p.start, p.end]


def spoken(source, parts, options, prompt):
    start = perf_counter()
    baseline = selection.local(parts, options, prompt, 3)
    result = {
        "minilm": {
            "seconds": elapsed(start),
            "cuts": [interval(p) for p, _ in baseline],
        }
    }
    events = []

    def emit(sender, recipient, message, candidate=None, cut=None, kind="handoff"):
        if sender == "Editor" and "draft" not in result:
            result["draft"] = {"seconds": elapsed(start), "cuts": [interval(cut)]}
        if sender == "Reviewer" or kind == "unavailable":
            events.append(kind)
            if kind == "unavailable":
                print(message, flush=True)

    job = {"prompt": prompt, "count": 1, "bounds": BOUNDS}
    picks = agents.orchestrate(
        agents.Model(1),
        parts,
        options,
        baseline,
        agents.audio_peaks(FFMPEG, source),
        job,
        emit,
    )
    # Mirror main.run's single-clip fallback while keeping its provenance.
    chosen = picks or baseline[:1]
    result["agents"] = {
        "seconds": elapsed(start),
        "cuts": [interval(p[0]) for p in chosen],
        "outcome": "approved" if picks else "fallback" if baseline else "empty",
        "events": events,
    }
    return result


def visual(source, duration, prompt):
    indexed = source.with_name(vision.INDEX).exists()
    start = perf_counter()
    result = vision.search(FFMPEG, source, duration, prompt, lambda _: None)
    seconds = elapsed(start)
    row = {"times": [p["time"] for p in result["matches"]], "indexed": indexed}
    if not indexed:
        row["cold_s"] = seconds
    # A repeat also warms the prompt-specific detail crops on an existing index.
    start = perf_counter()
    repeat = vision.search(FFMPEG, source, duration, prompt, lambda _: None)
    row["seconds"] = elapsed(start)
    if row["times"] != [p["time"] for p in repeat["matches"]]:
        raise ValueError("Inconsistent frame ranking on warm repeat")
    return {"clip": row}


def check_render(source, interval_s, case_id):
    with av.open(str(source)) as media:
        duration = media.duration / av.time_base
    words = selection.clean(main.speech(FFMPEG, source, None), duration)
    cut = selection.Passage(*interval_s, "")
    folder = source.parent / case_id
    folder.mkdir(exist_ok=True)
    spoken_words = [w for w in words if w[1] > cut.start and w[0] < cut.end]
    cut = refine(FFMPEG, source, cut, [cut], duration, BOUNDS[1])
    render(FFMPEG, source, folder, 1, cut, spoken_words, "blur", True)
    with av.open(str(folder / "1.mp4")) as media:
        frame = next(media.decode(video=0))
        seconds = media.duration / av.time_base
        if (frame.width, frame.height) != (720, 1280) or abs(
            seconds - (cut.end - cut.start)
        ) > 0.25:
            raise ValueError("Unexpected output dimensions or duration")
    with av.open(str(folder / "1.mp4")) as media:
        next(media.decode(audio=0))
    return {
        "cut": interval(cut),
        "seconds": round(seconds, 3),
        "size": [frame.width, frame.height],
    }


def run(cases, videos, output):
    output.parent.mkdir(exist_ok=True, parents=True)
    results = {"dataset_sha256": dataset_hash(), "preparation": {}, "results": {}}
    for key in dict.fromkeys(case["video"] for case in cases):
        batch = [case for case in cases if case["video"] == key]
        source = source_file(CACHE / key, videos[key])
        with av.open(str(source)) as media:
            duration = media.duration / av.time_base
        if any(c["category"] != "visual" for c in batch):
            parts, options, timings = transcript(source, duration)
            results["preparation"][key] = timings
        for case in batch:
            case_id = case["id"]
            print(case_id, flush=True)
            if case["category"] == "visual":
                row = visual(source, duration, case["prompt"])
            else:
                row = spoken(source, parts, options, case["prompt"])
            results["results"][case_id] = row
            save(results, output)
    return results


def dataset_hash():
    return hashlib.sha256(DATA.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def save(results, output):
    temp = output.with_suffix(".tmp")
    temp.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    temp.replace(output)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--limit", type=int, help="Run the first N cases")
    subset.add_argument("--ids", nargs="+", help="Run specific case IDs")
    subset.add_argument(
        "--rescore", type=Path, help="Recompute metrics from a saved JSON run"
    )
    parser.add_argument(
        "--render", nargs="+", default=[], help="Check selected spoken exports by ID"
    )
    parser.add_argument("--output", type=Path, default=CACHE / "latest.json")
    args = parser.parse_args()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    cases = data["cases"]
    if args.rescore:
        results = json.loads(args.rescore.read_text(encoding="utf-8"))
        if results["dataset_sha256"] != dataset_hash():
            parser.error("Dataset has changed since this run")
        cases = [c for c in cases if c["id"] in results["results"]]
    else:
        if args.limit is not None and args.limit < 1:
            parser.error("Use a positive limit")
        if args.ids:
            cases = [case for case in cases if case["id"] in args.ids]
            if set(args.ids) != {case["id"] for case in cases}:
                parser.error("Unknown case ID")
        cases = cases[: args.limit]
    spoken_ids = {c["id"]: c["video"] for c in cases if c["category"] != "visual"}
    if set(args.render) - spoken_ids.keys():
        parser.error("Render IDs must refer to selected spoken cases")
    if not args.rescore:
        results = run(cases, data["videos"], args.output)
    for case_id in args.render:
        row = results["results"][case_id]
        if not row["agents"]["cuts"]:
            print(f"{case_id} returned no cut to render")
            continue
        key = spoken_ids[case_id]
        source = source_file(CACHE / key, data["videos"][key])
        row["render"] = check_render(source, row["agents"]["cuts"][0], case_id)
    results["summary"] = summarize(cases, results)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save(results, args.output)
    print(json.dumps(results["summary"], indent=2))


if __name__ == "__main__":
    cli()
