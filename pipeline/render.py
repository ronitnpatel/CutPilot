import re
import subprocess
import textwrap
from dataclasses import replace


def pause_edge(ffmpeg, source, timestamp, direction):
    """Extend an edge into a nearby pause if Whisper stopped inside a word."""
    offset = max(0, timestamp - 1)
    scan = subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-ss",
            str(offset),
            "-t",
            "2",
            "-i",
            str(source),
            "-vn",
            "-af",
            "silencedetect=noise=-36dB:d=0.16",
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        timeout=15,
    )
    intervals = re.findall(
        r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)",
        scan.stderr.decode(errors="ignore"),
        re.DOTALL,
    )
    candidates = []
    for a, b in intervals:
        start, end = float(a) + offset, float(b) + offset
        margin = min(0.2, (end - start) / 2)
        edge = start + margin if direction > 0 else end - margin
        if start + margin <= timestamp <= end - margin:
            return timestamp
        if 0 <= (edge - timestamp) * direction <= 0.55:
            candidates.append(edge)
    return round(
        min(candidates, key=lambda t: abs(t - timestamp), default=timestamp), 3
    )


def refine(ffmpeg, source, clip, others, duration, maximum):
    # Only extend into free space. Keep the original set of caption words.
    floor = max((q.end for q in others if q.end <= clip.start), default=0)
    ceiling = min((q.start for q in others if q.start >= clip.end), default=duration)
    end = min(ceiling, clip.start + maximum, pause_edge(ffmpeg, source, clip.end, 1))
    start = max(floor, end - maximum, pause_edge(ffmpeg, source, clip.start, -1))
    return replace(clip, start=round(start, 3), end=round(end, 3))


def stamp(seconds):
    h, cs = divmod(max(0, round(seconds * 100)), 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def cues(words, clip):
    group = []
    for start, end, token in words:
        if end <= clip.start or start >= clip.end:
            continue
        if not group:
            begin = max(start, clip.start)
        group.append(token)
        text = " ".join(group)
        if token.endswith((".", "?", "!", ",")) or end - begin > 2.2 or len(text) > 32:
            yield begin - clip.start, min(clip.end, end) - clip.start, text
            group = []
    if group:
        yield begin - clip.start, min(clip.end, end) - clip.start, " ".join(group)


def captions(words, clip):
    content = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,45,&H00FFFFFF,&H00FFFFFF,&H00181818,&H99000000,-1,0,0,0,100,100,0,0,1,3,1,2,44,44,264,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups = list(cues(words, clip))
    for i, (start, end, text) in enumerate(groups):
        limit = groups[i + 1][0] if i + 1 < len(groups) else clip.end - clip.start
        end = min(limit, end + 0.38)
        if end <= start:
            continue
        safe = text.replace("\\", "").replace("{", "").replace("}", "")
        line = r"\N".join(textwrap.wrap(safe, width=26, break_long_words=False))
        content += f"Dialogue: 0,{stamp(start)},{stamp(end)},Default,,0,0,0,,{line}\n"
    return content


def render(ffmpeg, source, folder, index, clip, words, layout, subtitles):
    if layout == "blur":
        graph = (
            "[0:v]split[base][front];"
            "[base]scale=180:320:force_original_aspect_ratio=increase,crop=180:320,"
            "gblur=sigma=10,eq=brightness=-0.14,scale=720:1280,setsar=1[bg];"
            "[front]scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        graph = (
            "[0:v]scale=720:1280:force_original_aspect_ratio=increase,"
            "crop=720:1280,setsar=1"
        )
    if subtitles:
        (folder / "captions.ass").write_text(captions(words, clip), encoding="utf-8")
        graph += ",ass=captions.ass"
    duration = round(clip.end - clip.start, 3)
    command = [
        str(ffmpeg),
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        str(clip.start),
        "-i",
        str(source),
        "-t",
        str(duration),
        "-filter_complex_threads",
        "3",
        "-filter_complex",
        graph + "[out]",
        "-map",
        "[out]",
        "-map",
        "0:a:0",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        f"{index}.mp4",
    ]
    subprocess.run(command, check=True, timeout=360, cwd=folder)
