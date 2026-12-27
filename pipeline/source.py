import os
import shutil
import time
from pathlib import Path

import av
import imageio_ffmpeg
import yt_dlp

ROOT = Path(".cutpilot").resolve()
MAX_SOURCE_SECONDS = 60 * 60
DEMOS = {"nasa.bennu": "bennu", "nasa.hubble": "hubble"}


class UserError(Exception):
    pass


def prepare():
    for group in ("cache", "jobs"):
        root = ROOT / group
        root.mkdir(exist_ok=True, parents=True)
        for entry in root.iterdir():
            if entry.is_dir() and time.time() - entry.stat().st_mtime > 86400:
                shutil.rmtree(entry, ignore_errors=True)
    binary = ROOT / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not binary.is_file():
        shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), binary)
    return binary


def check_length(duration):
    if not duration or duration > MAX_SOURCE_SECONDS or duration < 30:
        raise UserError(
            "Choose a recorded video between 30 seconds and 60 minutes long."
        )


def fetch(video_id, ffmpeg, progress):
    if video_id in DEMOS:
        progress("Opening cached NASA Goddard interview")
        source = ROOT / "evaluation" / DEMOS[video_id] / "source.webm"
        if not source.is_file():
            raise UserError(
                "This NASA sample is not cached. See docs/auto-search.md for setup."
            )
        return source, media_duration(source)
    directory = ROOT / "cache" / video_id
    directory.mkdir(exist_ok=True)
    source = directory / "source.mp4"
    if not source.exists():
        progress("Loading video information")
        options = {
            "format": "bv[height<=720][ext=mp4][vcodec^=avc]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv[height<=720][ext=mp4]+ba[ext=m4a]",
            "outtmpl": str(directory / "source.%(ext)s"),
            "merge_output_format": "mp4",
            "ffmpeg_location": str(ffmpeg),
            "js_runtimes": {"node": {}},
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "retries": 2,
            "max_filesize": 2 * 1024**3,
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(
                    "https://www.youtube.com/watch?v=" + video_id, download=False
                )
                if info.get("is_live") or info.get("id") != video_id:
                    raise UserError("Use a public, recorded YouTube video.")
                check_length(info.get("duration"))
                progress("Downloading the source video")
                ydl.process_info(info)
        except yt_dlp.utils.DownloadError as exc:
            raise UserError(
                "YouTube could not provide this video. Check that it is public and unrestricted, or try again later."
            ) from exc
    if not source.exists():
        raise UserError(
            "Could not get an MP4 under the download limit. Try a shorter video."
        )
    duration = media_duration(source)
    os.utime(directory, None)
    return source, duration


def media_duration(source):
    with av.open(str(source)) as media:
        if not media.streams.audio or not media.streams.video or not media.duration:
            raise UserError("The source must include video and spoken audio.")
        duration = media.duration / av.time_base
        check_length(duration)
    return duration
