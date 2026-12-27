"""Local text-to-frame retrieval. The search path never reads speech or captions."""

import base64
import re
import subprocess

import av
import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from .source import UserError

REPO = "Xenova/clip-vit-base-patch32"
REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"
INDEX = f"frames-{REVISION[:8]}-v2.npz"
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)


def weights(name):
    try:
        return hf_hub_download(REPO, name, revision=REVISION)
    except OSError as exc:
        raise UserError(
            "Could not load CLIP. Check the model download and retry."
        ) from exc


def session(kind):
    config = ort.SessionOptions()
    config.intra_op_num_threads = 4
    return ort.InferenceSession(
        weights(f"onnx/{kind}_model_quantized.onnx"),
        config,
        providers=["CPUExecutionProvider"],
    )


def normalize(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-8)


def pixels(frame):
    ratio = frame.width / frame.height
    w, h = round(224 * max(1, ratio)), round(224 * max(1, 1 / ratio))
    rgb = frame.reformat(
        width=w, height=h, format="rgb24", interpolation="BICUBIC"
    ).to_ndarray()
    normalized = (rgb.astype(np.float32) / 255 - MEAN) / STD
    # Overlapping crops cover both speakers in split-screen recordings.
    for fraction in (0.5, 0, 1) if max(w, h) > 250 else (0.5,):
        y, x = int((h - 224) * fraction), int((w - 224) * fraction)
        yield normalized[y : y + 224, x : x + 224].transpose(2, 0, 1)


def build_index(source, duration, progress):
    progress("Loading CLIP for local frame analysis")
    model = session("vision")
    timestamps, vectors, batch = [], [], []

    def encode():
        result = model.run(["image_embeds"], {"pixel_values": np.stack(batch)})[0]
        vectors.append(normalize(result))
        batch.clear()

    with av.open(str(source)) as media:
        stream = media.streams.video[0]
        stream.thread_type = "AUTO"
        stream.thread_count = 4
        target = 1
        for frame in media.decode(stream):
            if frame.time is None or frame.time < target:
                continue
            timestamps.append(round(frame.time, 4))
            batch.extend(pixels(frame))
            target += 2
            if len(timestamps) % 4 == 0:
                encode()
                if len(timestamps) % 32 == 0 or len(timestamps) == 8:
                    progress(
                        f"Scout scanned {len(timestamps)} frames · {min(100, int(frame.time * 100 / duration))}%"
                    )
    if batch:
        encode()
    if not vectors:
        raise UserError("Could not decode video frames for visual search.")
    times, embeddings = (
        np.array(timestamps),
        np.concatenate(vectors).reshape(len(timestamps), -1, 512),
    )
    path = source.with_name(INDEX)
    temporary = path.with_suffix(".tmp.npz")
    np.savez(temporary, times=times, embeddings=embeddings)
    temporary.replace(path)
    return times, embeddings


def query_vectors(prompts):
    tokenizer = Tokenizer.from_file(weights("tokenizer.json"))
    tokenizer.enable_truncation(77)
    model = session("text")
    vectors = []
    for prompt in prompts:
        description = re.sub(
            r"^(?:find|show me|look for)\s+", "", prompt, flags=re.IGNORECASE
        )
        ids = tokenizer.encode(description).ids
        vector = model.run(
            ["text_embeds"], {"input_ids": np.array([ids], dtype=np.int64)}
        )[0]
        vectors.append(normalize(vector)[0])
    return np.stack(vectors)


def query_vector(prompt):
    return query_vectors([prompt])[0]


def guided_shortlist(times, vectors, query, ranges):
    """Reserve nearby shots for each top dialogue hit before global suppression."""
    scores = vectors @ query
    candidates = []
    for start, end in ranges:
        indices = np.flatnonzero((times >= start) & (times <= end))
        order = indices[np.argsort(-scores[indices].max(axis=1), kind="stable")]
        kept = 0
        for i in order:
            if any(abs(times[i] - t) < 4 for t, _ in candidates):
                continue
            candidates.append((float(times[i]), int(scores[i].argmax())))
            kept += 1
            if kept == 2 or len(candidates) == 8:
                break
        if len(candidates) == 8:
            break
    return candidates


def shortlist(times, vectors, query):
    similarities = vectors @ query
    scores = similarities.max(axis=1)
    vectors = vectors[np.arange(len(times)), similarities.argmax(axis=1)]
    picks = []
    for i in np.argsort(-scores, kind="stable"):
        if any(
            abs(times[i] - times[j]) < 15 or vectors[i] @ vectors[j] > 0.96
            for j in picks
        ):
            continue
        picks.append(i)
        if len(picks) == 12:
            break
    return [(float(times[i]), int(similarities[i].argmax())) for i in picks]


def detail_views(frame, region):
    # Recheck the winning square at two scales, including its four corners.
    ratio = frame.width / frame.height
    w, h = round(288 * max(1, ratio)), round(288 * max(1, 1 / ratio))
    rgb = frame.reformat(width=w, height=h, format="rgb24").to_ndarray()
    f = (0.5, 0, 1)[region]
    x, y = int((w - 288) * f), int((h - 288) * f)
    views = [list(pixels(frame))[region]]
    for dx, dy in ((32, 32), (0, 0), (0, 64), (64, 0), (64, 64)):
        crop = rgb[y + dy : y + dy + 224, x + dx : x + dx + 224]
        views.append(((crop.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1))
    return np.stack(views)


def rerank(source, candidates, query, progress, ranges=()):
    results = []
    model = None
    with av.open(str(source)) as media:
        media.streams.video[0].thread_type = "AUTO"
        for i, (time, region) in enumerate(candidates):
            path = source.with_name(f"{INDEX}-detail-{time}-{region}.npz")
            if not path.exists():
                progress(
                    f"Scout checking nearby frames · {i + 1} of {len(candidates)} shots"
                )
                model = model or session("vision")
                times, vectors = [], []
                target = max(time - 1.5, 0)
                media.seek(int(target * av.time_base))
                for frame in media.decode(video=0):
                    if frame.time is None or frame.time < target - 0.002:
                        continue
                    if target > time + 1.5:
                        break
                    batch = detail_views(frame, region)
                    vectors.append(
                        normalize(
                            model.run(["image_embeds"], {"pixel_values": batch})[0]
                        )
                    )
                    times.append(frame.time)
                    target += 0.5
                if not times:
                    continue
                tmp = path.with_suffix(".tmp.npz")
                np.savez(tmp, times=times, vectors=vectors)
                tmp.replace(path)
            with np.load(path, allow_pickle=False) as data:
                times = data["times"]
                scores = (data["vectors"] @ query).max(axis=1)
                if ranges:
                    keep = np.logical_or.reduce(
                        [(times >= a) & (times <= b) for a, b in ranges]
                    )
                    if not keep.any():
                        continue
                    scores[~keep] = -np.inf
                best = scores.argmax()
                results.append(
                    {
                        "time": round(float(times[best]), 4),
                        "score": round(float(scores[best]), 4),
                    }
                )
    if not results:
        raise UserError("No frames could be previewed. Try another video.")
    return sorted(results, key=lambda item: -item["score"])[:3]


def thumbnail(ffmpeg, source, timestamp):
    jpeg = subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-loglevel",
            "error",
            "-ss",
            str(max(0, timestamp - 0.001)),
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale=480:270:force_original_aspect_ratio=decrease",
            "-q:v",
            "3",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "pipe:1",
        ],
        check=True,
        timeout=30,
        stdout=subprocess.PIPE,
    ).stdout
    if not jpeg:
        raise UserError("Could not read a preview for this match.")
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def search(ffmpeg, source, duration, prompt, progress, *, ranges=(), alternatives=()):
    path = source.with_name(INDEX)
    if path.exists():
        progress("Reading saved CLIP frame index")
        with np.load(path, allow_pickle=False) as index:
            times, vectors = index["times"], index["embeddings"]
    else:
        times, vectors = build_index(source, duration, progress)
    if ranges:
        nearby = np.logical_or.reduce([(times >= a) & (times <= b) for a, b in ranges])
        progress(f"Comparing {nearby.sum()} frames around matching dialogue")
        # Both cosines use the same CLIP encoder. Keep the original subject dominant.
        vectors_text = query_vectors([prompt, *alternatives])
        query = vectors_text[0]
        if alternatives:
            query = 0.65 * query + 0.35 * vectors_text[1:].mean(axis=0)
        candidates = guided_shortlist(times[nearby], vectors[nearby], query, ranges)
        matches = (
            rerank(source, candidates, query, progress, ranges) if candidates else []
        )
    else:
        progress(f"Comparing your description with {len(times)} frames")
        query = query_vector(prompt)
        candidates = shortlist(times, vectors, query)
        matches = rerank(source, candidates, query, progress)
    for item in matches:
        item["image"] = thumbnail(ffmpeg, source, item["time"])
    return {
        "frames": len(times),
        "shortlist": len(candidates),
        "duration": duration,
        "matches": matches,
        **({"guidedFrames": int(nearby.sum())} if ranges else {}),
    }
