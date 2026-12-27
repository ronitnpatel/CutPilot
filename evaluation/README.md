# CutPilot benchmark

[Annotated cases](dataset.json) · [Predictions and aggregates](results.json) · [Runner](run.py) · [Scoring](metrics.py)

## Findings

**MiniLM was the stronger default for spoken search on these recordings.** The agents recovered one first-choice miss and lost four MiniLM hits. Three positive queries produced no shortlist for either path. A useful next experiment would let viewers choose from MiniLM's top three before asking the Editor to adjust the cut.

| Spoken selection | Hit@1 | Hit@3 | Full target included | Mean temporal IoU (18 cases) | Mean latency (22 queries) |
| --- | ---: | ---: | ---: | ---: | ---: |
| MiniLM | 14/19 | 15/19 | 14/19 | 0.687 | 0.40 s |
| Scout → Editor → Reviewer | 11/19 | — | 9/19 | 0.521 | 22.38 s |

**No-match accuracy was 1/3 for both spoken paths.** Both abstained on the unrelated bread recipe and returned clips for two plausible but absent topics, gyroscope repair and lunar reddening. Neither workflow used a fallback in this run.

**Review added 9.12 seconds on average with no boundary changes.** On the 16 of 19 positive requests that completed the agent workflow, the first draft took 17.73 seconds on average and the approved selection took 26.85 seconds. Both scored 11/16 for Hit@1, 9/16 for inclusion and 0.586 mean temporal IoU. All 16 first drafts passed immediately. There were no revisions to evaluate, so the effect of acting on corrective feedback remains unknown.

**CLIP scored 6/8 at both rank one and rank three.** The first frame for E05 shows the speaker gesturing beside an eclipse image without holding the requested glasses. The other scored miss was a labeling edge case described below. All eight repeat searches returned identical timestamps and averaged 0.76 seconds.

| Cached operation | Pairs | Cold mean | Repeat mean |
| --- | ---: | ---: | ---: |
| Transcribe a video → read saved words | 4 | 14.92 s | 0.013 s |
| Build CLIP index and search → repeat same search | 3 | 32.93 s | 0.78 s |

**Render checks** used two saved agent selections. FFmpeg produced captioned 720 × 1280 MP4s for H01 (41.79 s) and B01 (30.46 s). Both decoded with audio and video, matched the refined duration within 0.25 seconds and showed captions on inspection. Only B01 contained the requested moment.

## What changed after retrieval?

![Top cuts on the same Hubble timeline. MiniLM covers the magnification answer but misses the ship comparison. The reviewed cuts reverse both outcomes.](cuts.svg)

For **H01**, the answer falls at 89–95 seconds. MiniLM's first result covers it. The agents chose a later passage about discoveries starting at 163 seconds, and review accepted it. For **H03**, the comparison to a fictional ship was MiniLM's second result. The agents brought it to the top. Both decisions came from the same interview and candidate generator.

Two other misses point to different changes an engineer could test.

- **B02 · No eligible cut.** The speaker discusses fuel savings during an isolated 21-second answer. The [window builder](../pipeline/selection.py) stops at gaps longer than four seconds, so no 30–60 second candidate contains the target. A better reranker alone cannot recover it.
- **B09 · Annotation precision.** CLIP returned 172.005 seconds, five milliseconds past the end of the labeled parachute window. Inspecting the frame confirmed the canopy is visible. The reported score keeps the original strict miss. Future labels for brief shots need frame-level boundaries.

These are single-run observations from four English-language interviews with clear speech and frequent title cards. The samples share speakers and videos, reference edits are subjective and there are only three negatives. The results say little about noisy streams, overlapping speakers, long podcasts or export quality beyond the two checks.

## Dataset

The 30 prompts cover 11 spoken topics, five indirect questions, three audible reactions or corrections, eight visual searches and three absent topics. The spoken comparison uses the same 19 positive and three negative prompts for each approach. Audio cases test dialogue plus changes in volume, with no separate sound classifier.

| NASA Goddard recording | Length | Cases |
| --- | ---: | --- |
| [Hubble and gravitational lensing · Padi Boyd](https://svs.gsfc.nasa.gov/12299/) | 3:30 | H01–H08 |
| [OSIRIS-REx Earth flyby · Michelle Thaller](https://svs.gsfc.nasa.gov/12713/) | 3:17 | B01–B09 |
| [PACE and ocean color · Dalia Kirschbaum](https://svs.gsfc.nasa.gov/14566/) | 6:29 | P01–P07 |
| [Solar eclipse · Nicholeen Viall](https://svs.gsfc.nasa.gov/12565/) | 7:26 | E01–E06 |

Labels were set before retrieval. I used NASA's timed captions to locate statements, checked the recording audio at the targets, inspected sampled frames and checked shot boundaries at one-second intervals. I checked absent topics against each full publisher transcript. Reference edits are one annotator's judgment of a useful answer or exchange. B02 has a target but no reference edit because the isolated answer is shorter than 30 seconds.

The [dataset](dataset.json) identifies the exact WebM downloads, SHA-256 checksums and caption URLs. No recordings or transcripts are tracked. Using the publisher files bypasses YouTube ingestion and fixes the time origin. The models receive the prompts and normal pipeline inputs. The runner never supplies reference times, evidence or publisher captions to retrieval or review.

## Scoring

- **Hit Rate@1 and @3** count positive queries with a match among the first one or three results. Spoken cuts must cover the midpoint of an evidence range with one second of tolerance on either side. Visual timestamps must fall inside a labeled shot, including its start and excluding its end, with no padding. Any listed range qualifies. Short lists stay in the denominator. The agent workflow requests one clip.
- **Target inclusion** requires the first cut to contain an entire evidence range without tolerance. **Temporal IoU** divides intersection duration by union duration for the first cut and the reference edit. Empty results score zero on positives. Visual searches return frames, so clip metrics do not apply.
- **No-match accuracy** is the fraction of the three absent topics that return no cut. The application falls back to MiniLM if review produces no approved cut. A rejected proposal followed by fallback still returns a result. CLIP has no abstention threshold and was tested only on present shots.
- **Agent completion** counts positive requests that produced an approved, validated selection before fallback. The result file records the outcome and review events separately from relevance.
- **Reviewer comparison** pairs the first Editor proposal with the final approved clip in the same one-clip run. The draft is where execution could have stopped without review. This comparison includes any re-selection after rejection and excludes cases without an approved output.

## Reproduce

Run from the repository root with Python 3.13 in a virtual environment. Install the [project dependencies](../requirements.txt) and run Ollama locally on its default port for agent decisions. The first inference run needs internet access for the selected recordings and any missing model weights.

```sh
python -m pip install -r requirements.txt
python -m evaluation.run --rescore evaluation/results.json
ollama pull phi3:mini
python -m evaluation.run --ids H01 H05
python -m evaluation.run --render H01 B01
```

Rescoring alone works offline without media, model weights or a running Ollama server. Add `--render H01 B01` to the rescore command to export just those saved cuts using the original recordings and Whisper. Use `--limit 2` for the first two cases or `--output path.json` for a separate run. The default output is `.cutpilot/evaluation/latest.json`. The runner checkpoints after each case, then adds scores and aggregates. If Ollama is unavailable, check `events` and `outcome` for fallback before comparing results.

Original recordings, Whisper words, CLIP indexes, detailed crops and optional renders stay under `.cutpilot/evaluation/`. Use a fresh cache directory for cold measurements or after changing Whisper models. A warm rerun omits unavailable cold timings.

## Measurement setup

- Intel Core Ultra 7 256V, 16 GB RAM, Windows 11, CPU inference. Python 3.13.5, ONNX Runtime 1.32.0, Faster Whisper 1.2.1 with `base.en` int8, four threads and beam size three. MiniLM-L6-v2 uses the quantized AVX2 ONNX model. CLIP ViT-B/32 uses quantized Xenova weights at `6b7c5237`. Ollama 0.40.25 served `phi3:mini` (3.8B, Q4_0, digest `4f2222927938`) at temperature zero with a 4,096-token context.
- One sequential pass with weights already on disk. Spoken latency starts after transcript cleanup and window construction. Both paths share the same timed MiniLM top-three retrieval. Agent time also includes audio analysis and all model calls, including the initial model load. Scores use proposed 30–60 second cuts before FFmpeg pause refinement.
- Visual latency includes thumbnail extraction. Each query runs twice and the runner checks that the rankings agree. Reported warm times use the second call with both the frame index and detail crops cached. Cold comparisons use the first prompt on each newly indexed video and its own repeat. Downloads and exports are excluded.
