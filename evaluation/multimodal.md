# CutPilot multimodal benchmark

Ten queries on the Hubble and Bennu interviews from the [historical suite](README.md). The historical results use different cases and remain in that report. This suite uses the same checksum-verified source files for all search methods.

## What is scored

- **Auto scene match.** Its first proposed cut must contain the midpoint of every required reference interval. Each modality is scored separately as well. A no-match case passes when Auto returns no clip and reports no retrieval error. Timing is scored before export or boundary refinement.
- **Single-modality controls.** Transcript Search's first cut is checked against the spoken target midpoint. Visual Search's first frame is checked against the annotated shot. Each receives the original prompt. They answer narrower questions than Auto on combined cases, so the per-modality scores keep the tasks distinct.
- **Routing and tools.** Compare the required route set to the annotated intent and preserve the executed calls, errors and optional plan decisions. Optional audio is excluded from the required route set.
- **Parallelism.** For three cases, warm the caches with the initial search, then run the same Auto retrieval path three times at each worker count. Alternate worker order and report median retrieval time, actual worker count, top fused evidence, and the longest observed overlap between two completed tool calls. The paired timing excludes ingestion, Scout selection, editing, export, and judging. The initial search still records search-and-selection time and the proposed cut.

## Reference labels

The [case file](multimodal_cases.json) contains the source identifier and timestamp intervals, or an expected route set on absent requests. The spoken and visual intervals reuse source checks from the historical H01, H05, H06, H08, B01, B04, and B06 cases, with additional local transcript and frame checks for the speech near the lensing animation and the transiting planets. The Hubble audio target is a soundtrack-level rise around 70 seconds. An FFmpeg decode measured half-second RMS of −51.1 dBFS at 69.5 seconds and −25.5 dBFS at 70 seconds. This label does not identify a speaker or sound type. The absent keyboard case pairs an actual spoken topic with a visual that was absent in frames sampled every three seconds across the interview. Ground truth stays out of retrieval and editing.

These are two short, clear-speech English recordings. The cases reuse some scenes across query styles. Results describe this sample and the timed machine.

## Search results

| Check | Auto | Single-modality control |
| --- | ---: | ---: |
| Positive cases with every required cue in the first proposed cut | 8/8 | — |
| Spoken target in the first cut | 7/7 | 7/7 Transcript Search |
| Visual target in the first cut or frame | 6/6 | 5/6 Visual Search |
| Required routes match the annotation | 10/10 | — |
| Absent requests that returned no cut | 1/2 | — |

Auto recorded no retrieval errors or fallbacks. Scout chose transcript expansion for the broad Hubble query (M01), and transcript expansion plus optional audio analysis for the broad Bennu query (M02). On this CPU run, positive requests took about 27–88 seconds through selection. The timed worker comparison below covers the retrieval portion of that path.

## What the clips show

- **M02 · A broad visual request.** The first frame from Visual Search fell outside the annotated scale graphic. Auto proposed a cut from 14.44 to 44.66 seconds covering both the comparison in the dialogue and the graphic.
- **M07 · A timestamp hit can still cut off the answer.** The cut ends at 117.86 seconds. It covers the target midpoint at 117.5 seconds, then ends before the explanation that heat changes the meteorites' chemistry. A separate dialogue review can catch this type of miss.
- **M09 · False match on a plausible topic.** The gyroscope repair query correctly routed to speech but returned a general introduction to Hubble. On M10, Auto abstained when it could find the asteroid comparison in speech and could not find the requested keyboard.

## Parallel retrieval results

Three warm runs per worker setting on a Windows laptop with an Intel Core Ultra 7 256V. The longest overlap is the maximum across the three two-worker repeats.

| Case | One worker median | Two workers median | Lower median | Longest tool overlap |
| --- | ---: | ---: | ---: | ---: |
| M03 · Hubble transits | 1.32 s | 1.18 s | 10% | 0.86 s |
| M04 · Bennu size comparison | 2.63 s | 2.05 s | 22% | 1.20 s |
| M05 · Hubble lensing with volume rise | 1.94 s | 1.24 s | 36% | 0.72 s |

The top fused evidence had identical modality timestamps across all six runs of each case. The three-signal Hubble result paired dialogue at 69.84–78.42 s with the lensing animation at 77.51 s and the measured volume rise at 70.0–70.5 s.

## Dialogue judge pilot

DeepEval 4.3.7 ran G-Eval through the local `phi3:mini` model. The first prompt gave the model the viewer's full request. Two clips with complete spoken answers received failing scores. The second prompt used a short spoken answer as the reference. Scores are out of one with a passing threshold of 0.7.

| Case | Dialogue check against source | Full-request pilot | Spoken-reference pilot |
| --- | --- | ---: | ---: |
| M01 · Hubble gravity | Covers the explanation | 0.20 | 0.80 · pass |
| M02 · Bennu size | Gives the comparison and approximate size | 0.20 | 0.70 · pass |
| M07 · Bennu meteorites | Misses the explanation of atmospheric heating | 0.50 | 0.20 · fail |

The reference rubric agreed with the source checks on these three cases. They are the same cases used to diagnose and revise the rubric. The sample provides a useful demonstration and is too small to estimate judge reliability. The model also made an inaccurate claim in its M02 rationale about what the reference expected, so the score and reason still warrant review.

## Run locally

Activate the project virtual environment and start Ollama with `phi3:mini`. Run the deterministic benchmark first.

```powershell
python -m evaluation.multimodal_run --output .cutpilot/evaluation/multimodal.json
```

Use `--ids M01 M05` for a subset or `--repeats 0` to skip timing repetitions. The output checkpoints after each completed case. The runner reuses the historical media cache and may need network access to populate a fresh cache.

Run the judge separately on the saved Auto cuts. Use a small separate virtual environment because DeepEval and the project's Hugging Face dependency require different Click versions.

```powershell
python -m venv .cutpilot/judge-venv
.cutpilot\judge-venv\Scripts\python.exe -m pip install -r evaluation/judge-requirements.txt
.cutpilot\judge-venv\Scripts\python.exe -m evaluation.judge .cutpilot/evaluation/multimodal.json --ids M01 M02 M07 --output .cutpilot/evaluation/judge.json
```

[DeepEval G-Eval](https://deepeval.com/docs/metrics-llm-evals) uses one rubric for completeness and clarity of the spoken explanation. It compares the cut's Whisper words with a [short reference answer](judge_references.json) for each of the three pilot cases. The scope is dialogue. The default judge uses the same small local model as the agents, so judge scores are supplementary. Supply another installed Ollama model with `--model` to check sensitivity. The judge saves scores, short reasons, and failures separately.
