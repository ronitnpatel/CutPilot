"""Run the small Stage 3 suite on cached publisher recordings."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
from statistics import median
from time import perf_counter

import av

from pipeline import agents, auto, main, selection, vision

from .run import BOUNDS, CACHE, DATA, FFMPEG, interval, save, source_file, transcript

CASES = Path(__file__).with_name("multimodal_cases.json")


def matches(targets, cut):
    return {
        mode: bool(cut and cut[0] <= (start + end) / 2 < cut[1])
        for mode, (start, end) in targets.items()
    }


def auto_search(case, source, duration, workers, *, retrieval_only=False):
    events = []

    def emit(
        sender, receiver, message, candidate=None, cut=None, kind="handoff", **detail
    ):
        if kind.startswith("tool_") or kind in {"unavailable", "literal", "rules"}:
            events.append({"kind": kind, "message": message, **detail})

    job = {
        "id": case["video"],
        "prompt": case["prompt"],
        "count": 1,
        "bounds": BOUNDS,
        "subtitles": True,
    }
    previous = os.environ.get("CUTPILOT_WORKERS")
    os.environ["CUTPILOT_WORKERS"] = str(workers)
    try:
        start = perf_counter()
        args = (
            job, FFMPEG, source, duration, main.speech, lambda _: None,
            emit, lambda **_: None,
        )
        if retrieval_only:
            model = agents.Model(job["count"])
            model.remaining += 1 + job["count"]
            moments, words, _, report, engine, note = auto.retrieve(*args, model)
            picks, locked = [], {}
        else:
            picks, locked, words, report, engine, note = auto.run_auto(*args)
        seconds = round(perf_counter() - start, 4)
    finally:
        if previous is None:
            os.environ.pop("CUTPILOT_WORKERS")
        else:
            os.environ["CUTPILOT_WORKERS"] = previous
    pick = picks[0] if picks else None
    tools = [e["tool"] for e in events if e["kind"] == "tool_end"]
    overlap = max(
        (
            min(a["endedMs"], b["endedMs"]) - max(a["startedMs"], b["startedMs"])
            for i, a in enumerate(tools)
            for b in tools[i + 1 :]
        ),
        default=0,
    )
    dialogue = ""
    if pick:
        dialogue = " ".join(
            word for start, end, word in words
            if end > pick[0].start and start < pick[0].end
        )
    return {
        "seconds": seconds,
        "workers": report["workers"],
        "overlap_ms": round(max(0, overlap), 2),
        "routes": [r["modality"] for r in report["routes"] if not r.get("optional")],
        "cut": interval(pick[0]) if pick else None,
        "top_evidence": (
            [item.summary() for item in moments[0].items]
            if retrieval_only and moments
            else []
        ),
        "dialogue": dialogue,
        "evidence": locked[pick[2]].summary()["evidence"] if pick else [],
        "errors": report.get("errors", {}),
        "fallback": any(
            e["kind"] in {"unavailable", "literal", "rules", "tool_fallback"}
            for e in events
        ),
        "engine": engine,
        "note": note,
        "events": events,
    }


def run_case(case, source, duration, repeats):
    parts, options, _ = transcript(source, duration)
    prompt, targets = case["prompt"], case["targets"]
    row = {"video": case["video"], "prompt": prompt}
    expected = case.get("expected", list(targets))
    if "transcript" in expected:
        picks = selection.local(parts, options, prompt, 3)
        row["transcript"] = [interval(pick) for pick, _ in picks]
        first_cut = row["transcript"][0] if picks else None
        row["transcript_target_at_1"] = matches(targets, first_cut).get("transcript")
    if "visual" in expected:
        frames = vision.search(FFMPEG, source, duration, prompt, lambda _: None)
        row["visual"] = [frame["time"] for frame in frames["matches"]]
        if "visual" in targets:
            a, b = targets["visual"]
            row["visual_target_at_1"] = bool(
                row["visual"] and a <= row["visual"][0] < b
            )
    best = row["auto"] = auto_search(case, source, duration, 2)
    row["route_correct"] = set(best["routes"]) == set(expected)
    row["coverage"] = matches(targets, best["cut"])
    row["success"] = (
        not best["errors"]
        and (all(row["coverage"].values()) if targets else best["cut"] is None)
    )
    if case.get("timing") and repeats:
        runs = {1: [], 2: []}
        fields = ("seconds", "workers", "top_evidence", "overlap_ms", "errors", "fallback")
        for index in range(repeats):
            for count in ((1, 2) if index % 2 == 0 else (2, 1)):
                run = auto_search(case, source, duration, count, retrieval_only=True)
                runs[count].append({key: run[key] for key in fields})
        row["timing"] = {
            count: {
                "median_s": median(rep["seconds"] for rep in samples),
                "runs": samples,
            }
            for count, samples in runs.items()
        }
    return row


def summarize(rows):
    positive = [row for row in rows.values() if row["coverage"]]
    negative = [row for row in rows.values() if not row["coverage"]]
    summary = {
        "auto_positive": [sum(row["success"] for row in positive), len(positive)],
        "auto_no_match": [sum(row["success"] for row in negative), len(negative)],
        "required_routes": [sum(row["route_correct"] for row in rows.values()), len(rows)],
    }
    for mode in ("transcript", "visual"):
        all_auto = [row["coverage"][mode] for row in positive if mode in row["coverage"]]
        control = [row[f"{mode}_target_at_1"] for row in positive if mode in row["coverage"]]
        summary[mode] = {
            "auto_cut": [sum(all_auto), len(all_auto)],
            "control": [sum(control), len(control)],
        }
    return summary


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=CACHE / "multimodal.json")
    args = parser.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.repeats < 0 or (args.ids and set(args.ids) - {c["id"] for c in cases}):
        parser.error("Use known IDs and a nonnegative number of repeats.")
    videos = json.loads(DATA.read_text(encoding="utf-8"))["videos"]
    result = {
        "dataset_sha256": hashlib.sha256(CASES.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "model": agents.Model(1).name,
        "repeats": args.repeats,
        "cases": {},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    media = {}
    for case in cases:
        if args.ids and case["id"] not in args.ids:
            continue
        key = case["video"]
        if key not in media:
            source = source_file(CACHE / key, videos[key])
            with av.open(str(source)) as clip:
                media[key] = source, clip.duration / av.time_base
        row = run_case(case, *media[key], args.repeats)
        result["cases"][case["id"]] = row
        save(result, args.output)
        print(case["id"], row["success"], row["auto"]["cut"], row["auto"]["seconds"], flush=True)
    result["summary"] = summarize(result["cases"])
    save(result, args.output)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    cli()
