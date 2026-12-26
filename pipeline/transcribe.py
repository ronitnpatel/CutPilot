import os
import subprocess
import tempfile
from pathlib import Path


def around_frame(ffmpeg, source, anchor, progress):
    # A full 60-second cut on either side plus context for the Reviewer.
    offset = max(0, int(anchor) - 75)
    with tempfile.TemporaryDirectory(dir=source.parent) as directory:
        audio = Path(directory) / "context.wav"
        subprocess.run(
            [
                str(ffmpeg),
                "-nostdin",
                "-loglevel",
                "error",
                "-ss",
                str(offset),
                "-i",
                str(source),
                "-t",
                "151",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                str(audio),
            ],
            check=True,
            timeout=90,
        )
        return [
            [a + offset, b + offset, text] for a, b, text in transcribe(audio, progress)
        ]


def transcribe(source: Path, progress):
    from faster_whisper import WhisperModel

    name = os.getenv("WHISPER_MODEL", "base.en")
    try:
        model = WhisperModel(
            name,
            device="cpu",
            compute_type="int8",
            cpu_threads=4,
            local_files_only=True,
        )
    except (FileNotFoundError, OSError):
        progress("Downloading Whisper for local transcription")
        model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
    segments, info = model.transcribe(
        str(source),
        beam_size=3,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    words = []
    last = -10
    for segment in segments:
        if segment.end - last > 10:
            progress(
                f"Transcribing speech · {int(segment.end)} of {int(info.duration)} seconds"
            )
            last = segment.end
        for w in segment.words or []:
            if w.word.strip():
                words.append([round(w.start, 3), round(w.end, 3), w.word.strip()])
    return words
