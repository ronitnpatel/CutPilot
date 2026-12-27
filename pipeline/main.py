import json
import os
import re
import subprocess
import sys
import traceback
import uuid
from threading import Lock

from .agents import Model, audio_peaks, orchestrate, visual_cut
from .auto import run_auto
from .render import refine, render
from .selection import clean, groq, local, sentences, windows
from .source import DEMOS, ROOT, UserError, fetch, prepare
from .transcribe import around_frame, transcribe
from .vision import search

_output = Lock()


def send(**values):
    # Progress callbacks may run on different workers. Keep NDJSON records intact.
    with _output:
        print(json.dumps(values), flush=True)


def progress(message):
    send(stage=message)


def speech(ffmpeg, source, anchor):
    cache = source.with_name("words.json")
    if cache.exists():
        progress("Reading saved transcript")
        words = json.loads(cache.read_text(encoding="utf-8"))
    else:
        progress("Preparing local speech recognition")
        try:
            words = (
                transcribe(source, progress)
                if anchor is None
                else around_frame(ffmpeg, source, anchor, progress)
            )
        except Exception as exc:
            raise UserError(
                "Transcription failed. Check the Whisper model download and your connection."
            ) from exc
        if words and anchor is None:
            cache.write_text(json.dumps(words), encoding="utf-8")
    return words


def run(job):
    video_id = job["id"]
    if video_id not in DEMOS and not re.fullmatch(r"[\w-]{11}", video_id, re.ASCII):
        raise UserError("Invalid video ID.")
    ffmpeg = prepare()
    source, duration = fetch(video_id, ffmpeg, progress)
    events = []
    clips = []

    def emit(
        sender,
        recipient,
        message,
        candidate=None,
        cut=None,
        kind="handoff",
        choices=None,
        **details,
    ):
        event = {
            "seq": len(events) + 1,
            "sender": sender,
            "recipient": recipient,
            "message": message,
            "candidate": candidate,
            "kind": kind,
            **details,
        }
        if cut:
            event.update(start=cut.start, end=cut.end)
        if choices:
            event["choices"] = [{"start": p.start, "end": p.end} for p in choices]
        events.append(event)
        send(event=event, stage=message)

    visual = job.get("workflow") == "visual"
    auto = job.get("workflow") == "auto"
    agents = auto or visual or job.get("workflow") == "agents"
    retrieval = None
    note = ""
    evidence = anchor = None
    if visual:
        send(engine="Local visual search · CLIP")
        emit(
            "Orchestrator",
            "Scout",
            "Compare the description with video frames every two seconds. No transcript.",
            1,
        )
        evidence = search(ffmpeg, source, duration, job["prompt"], progress)
        matches = evidence["matches"]
        send(evidence=evidence)
        emit(
            "Scout",
            "Orchestrator",
            f"Compared {evidence['frames']} frames, then checked {evidence['shortlist']} scenes at half-second intervals. Kept the top {len(matches)}.",
            1,
            kind="ranked",
        )
        rank = job.get("visualRank")
        if rank is None:
            send(done=True)
            return
        if not 1 <= rank <= len(matches):
            raise UserError("That match is no longer available. Search again.")
        anchor = matches[rank - 1]["time"]
        stamp = f"{int(anchor // 60):02}:{int(anchor % 60):02}"
        emit(
            "Scout",
            "Editor",
            f"You chose #{rank} at {stamp}. Keep that frame in every cut.",
            1,
            kind="selected",
        )
    if not auto:
        words = clean(speech(ffmpeg, source, anchor), duration)
        progress("Looking for complete thoughts")
        parts = sentences(words)
        options = windows(parts, duration, job["bounds"])
        if not options and not visual:
            raise UserError(
                "Too little continuous speech. Try a wider duration range or another video."
            )
    picks = None
    engine = "Local semantic search · MiniLM"
    if auto:
        picks, locked, words, retrieval, engine, note = run_auto(
            job, ffmpeg, source, duration, speech, progress, emit, send
        )
    elif visual:
        model = Model(1)
        engine = f"Local · CLIP + {model.name}"
        send(engine=engine)
        progress("Choosing dialogue around the selected frame")
        picks = visual_cut(model, parts, options, job, anchor, duration, emit)
        if any(e["kind"] in {"unavailable", "timed"} for e in events):
            engine = "Local · CLIP + timing rules"
    elif agents:
        model = Model(job["count"])
        engine = f"Local agents · {model.name}"
        send(engine=engine)
        emit("Orchestrator", "Scout", "Searching the transcript with MiniLM.")
        baseline = local(parts, options, job["prompt"], job["count"] + 2)
        emit("Orchestrator", "Scout", "Checking the audio for sudden volume changes.")
        try:
            peaks = audio_peaks(ffmpeg, source)
        except (subprocess.SubprocessError, OSError):
            peaks = []
            emit("Orchestrator", "Scout", "Audio analysis failed. Using dialogue only.")
        picks = orchestrate(model, parts, options, baseline, peaks, job, emit)
        if not picks:
            engine = "Local semantic search · MiniLM fallback"
            send(engine=engine)
            emit(
                "Orchestrator",
                "MiniLM",
                "No approved cuts. Switching to semantic search.",
                kind="fallback",
            )
            picks = [(p, title, None) for p, title in baseline[: job["count"]]]
    elif os.getenv("GROQ_API_KEY"):
        progress("Analyzing the conversation with Groq")
        try:
            picks = groq(parts, options, job["prompt"], job["count"], job["bounds"])
            engine = "Groq · " + os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            engine += " · Groq unavailable or invalid response"
    if picks is None:
        progress("Finding moments that match your request")
        picks = local(parts, options, job["prompt"], job["count"])
    if not agents:
        picks = [(p, title, None) for p, title in picks]
    if not picks and not auto:
        raise UserError(
            "No suitable passages found. Try a different topic or a broader request."
        )
    send(engine=engine)
    job_id = uuid.uuid4().hex
    folder = ROOT / "jobs" / job_id
    folder.mkdir()
    intervals = [clip for clip, _, _ in picks]
    for index, (clip, title, candidate) in enumerate(picks, 1):
        progress(f"Checking audio boundaries for clip {index}")
        spoken = [w for w in words if w[1] > clip.start and w[0] < clip.end]
        clip = refine(ffmpeg, source, clip, intervals, duration, job["bounds"][1])
        if auto:
            anchor = locked[candidate].anchor
            if not (
                locked[candidate].contains(clip)
                and 0 <= clip.start < clip.end <= duration + 0.001
                and job["bounds"][0] - 1e-6
                <= clip.end - clip.start
                <= job["bounds"][1] + 1e-6
                and all(
                    i == index or clip.start >= other.end or clip.end <= other.start
                    for i, other in enumerate(intervals, 1)
                )
            ):
                raise UserError("The final edit failed the evidence or timing checks.")
        if visual and not (
            clip.start <= anchor < clip.end
            and job["bounds"][0] - 1e-6
            <= clip.end - clip.start
            <= job["bounds"][1] + 1e-6
        ):
            raise UserError(
                "The cut could not keep this frame within the requested duration."
            )
        intervals[index - 1] = clip
        message = f"Rendering clip {index} of {len(picks)}"
        if anchor is not None:
            message = f"Rendering {clip.end - clip.start:.1f}s in 9:16. The selected frame appears {anchor - clip.start:.1f}s in."
        if agents:
            emit(
                "Orchestrator" if candidate else "MiniLM",
                "Render",
                message,
                candidate,
                clip,
                "render",
            )
        else:
            progress(message)
        try:
            render(
                ffmpeg,
                source,
                folder,
                index,
                clip,
                spoken,
                job["layout"],
                job["subtitles"] and bool(spoken),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            if agents:
                emit(
                    "Render",
                    "Orchestrator",
                    "Could not render this clip.",
                    candidate,
                    clip,
                    "failed",
                )
            raise UserError(
                f"Rendering clip {index} failed. Check FFmpeg and free disk space."
            ) from exc
        if agents:
            emit(
                "Render", "Results", f"Clip {index} is ready.", candidate, clip, "ready"
            )
        clips.append(
            {
                "url": f"/api/media/{job_id}/{index}.mp4",
                "title": title,
                "candidate": candidate,
                "start": clip.start,
                "end": clip.end,
            }
        )
        send(clip=clips[-1])
    (folder / "captions.ass").unlink(missing_ok=True)
    note = note or (
        f"Found {len(picks)} of {job['count']} requested clips without overlap."
        if len(picks) < job["count"]
        else ""
    )
    if agents:
        manifest = {
            "retrieval": retrieval,
            "evidence": evidence,
            "job": job,
            "events": events,
            "clips": clips,
            "engine": engine,
            "note": note,
        }
        (folder / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
    send(done=True, note=note, replay=job_id if agents else None)


if __name__ == "__main__":
    try:
        run(json.load(sys.stdin))
    except UserError as exc:
        send(error=str(exc))
    except Exception:  # noqa: BLE001 - report failures at the worker boundary without leaking internals
        traceback.print_exc(file=sys.stderr)
        send(
            error="Processing failed. Check the local models, disk space and FFmpeg installation."
        )
