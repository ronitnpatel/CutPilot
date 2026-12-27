# Auto search walkthrough

Start Ollama with `phi3:mini` installed, run `npm run dev` from the project root, and open [CutPilot](http://127.0.0.1:3000/). Auto uses local inference. Keep the default one clip, 30–60 seconds, captions on and blurred background. Center crop may hide objects near the edges.

## Try the recordings

The sample buttons use the original NASA Goddard interviews [Bennu with Michelle Thaller](https://svs.gsfc.nasa.gov/12713/) and [Hubble with Padi Boyd](https://svs.gsfc.nasa.gov/12299/). Each button sets the source and a combined prompt. The app reads media, Whisper words and CLIP indexes from the local cache. No annotations, expected times or benchmark predictions enter the search.

On a fresh checkout, install the existing dependencies from `requirements.txt` in `.venv` and run `npm ci`. To fetch just these recordings with the existing checksum verification, run this once in PowerShell from the repository root. Skip it if both WebMs are already under `.cutpilot/evaluation/`.

```powershell
.venv\Scripts\python -c "import json; from evaluation.run import CACHE, DATA, source_file; videos=json.loads(DATA.read_text(encoding='utf-8'))['videos']; [print(source_file(CACHE/name, videos[name])) for name in ('bennu','hubble')]"
```

The first search may need internet access for missing model weights. A YouTube URL works independently of the NASA samples.

| Select | Prompt | What to check |
| --- | --- | --- |
| Hubble | Find where she explains how gravity works using an animation. | Check for the explanation of relativity and the animation around 01:21. Audio is optional. |
| Bennu | Find where she explains how big the asteroid is with a visual example. | Look for the size comparison starting around 00:28 and an optional volume rise. |
| Hubble → All three | Find where her voice gets louder as she explains how light bends and an animation plays on screen. | Audio is required. Check for a volume rise around 01:10 and the light-bending animation around 01:17. |
| Hubble | Find where she explains how to bake bread with an animation. | The transcript has no strong match. Auto skips the guided frame search and optional audio. |
| Bennu | Find the Eiffel Tower and a skyscraper beside a gray asteroid while she explains the size of the asteroid compared to a large building. | Speech around 00:28–00:34 and a graphic around 00:38.5. Both should survive export. |
| Hubble | Find a glowing ball on a black wire grid with a curved yellow line while she explains how a massive cluster bends starlight and the volume rises. | A volume rise at 01:10, dialogue about bending starlight and a graphic near 01:17.5. |
| Hubble | Find two dark dots crossing the face of a red star while she talks about two transiting planets. | The shot overlaps the sentence near 02:25.5. |
| Bennu → Topic | Find where she talks about meteorites and how their chemistry has changed. | Transcript evidence, without a CLIP or audio search. |
| Hubble | Show me two dark dots crossing the face of a red star. | A visual match near 02:25.5. Captions can still use Whisper after retrieval. |
| Hubble → Volume spike | Find a sudden spike in volume. | An energy rise, with the measured dB change. This does not identify the sound. |
| Bennu | Find the white keyboard with black keycaps while she explains the size of the asteroid compared to a large building. | Relevant dialogue, no strong visual evidence and no MP4. |
| Hubble | Find where she gives the recipe for sourdough bread. | No transcript match and no MP4. |

Click **Generate clips**. Click an evidence timestamp or thumbnail to seek the original, then **Back to clip**. **Play from beginning** starts a visually anchored export before the matched frame. Click **Replay handoffs** to see recorded events in sequence. The replay animation uses a fixed interval. It does not measure inference speed. Download any exports you want to keep. The existing cleanup removes job folders older than 24 hours when a new job starts.

## How an illustrated topic is searched

For a broad request such as “explain gravity with an animation,” Auto first looks for the spoken topic. If it finds evidence, Scout supplies up to four short transcript excerpts to the local model. The model proposes related speech terms and a possible visual description. The workflow shows these separately from measured evidence. When audio is optional, Scout can choose which extra searches to run based on the request and the strongest transcript match.

Speech expansion keeps words from the request or nearby dialogue. New sentence matches must be near a strong original hit and score at least 0.43. An unavailable model or invalid expansion leaves the literal subject in place. Specific shots, simple topic searches and direct volume requests skip expansion.

CLIP searches the indexed frames within eight seconds of up to five top dialogue matches and refines up to eight shots. The guided visual score uses 65% of the original subject's CLIP cosine and 35% of the proposed description's cosine. With no proposal it uses the subject alone. Building the initial index still requires scanning the video. The frame counts show how many indexed frames were compared for this request.

Audio is supporting evidence for these searches unless explicitly requested. A detected rise inside the matched span fills 5% of the gap between the base score and 1. Missing optional audio never blocks a clip. The energy detector measures the whole soundtrack, so it cannot confirm who got louder. If a required match is missing, audio cannot rescue it.

## Verify tool selection and concurrency

Select **Auto** and generate clips with the sample buttons. Expand **Scout** under **Tool calls** to see the alternatives offered to Phi-3 and the selected plan. Expand individual rows to inspect their input, result and timestamps in milliseconds relative to the start of Auto. The following are observations from individual cached runs on the Windows machine. Model decisions and timings can vary.

| Sample | What happened | What to inspect |
| --- | --- | --- |
| Hubble default | Scout selected related speech terms and skipped optional audio. The frame search needed those speech matches first. | Three tool calls in sequence. The gravity animation appears at about 01:21.5. |
| Bennu default | Scout chose both related terms and optional volume analysis. | Frame search ran from 11813.89 to 13075.21 ms and audio from 11816.92 to 12445.58 ms. The shorter interval falls inside the longer one. |
| Hubble → All three | The router required audio. Transcript search and audio ran together for about 394 ms. | The visual search waited for speech. The selected clip includes dialogue, the volume rise and the animation. |
| Hubble, two dark dots prompt above | A specific visual description allowed a full frame search in parallel with speech. | About 458 ms of overlap. No audio search. |

The bars share a scale that removes gaps between tool calls. Overlap is the sum of tool durations minus time spent with at least one tool active. With two workers this gives the time both were active. Model planning, review and encoding can take much longer. Overlap alone does not establish an end-to-end speedup. **Replay handoffs** displays the recorded events at a fixed pace and preserves the measured timings. Older recordings without tool events still replay.

### Who calls what

The router binds required searches to validated clauses. Guided search binds frame ranges to actual speech matches. Scout uses Ollama's constrained JSON choice format to pick a plan ID for optional calls. The dispatcher maps it to related words, audio, both or neither. The Editor can request one adjacent passage before committing to a cut when a boundary looks incomplete. The second Editor response must select a permitted cut. Rendering and evidence checks stay under application control.

| Tool | Input in the current source | Output |
| --- | --- | --- |
| `search_transcript` | Speech clause or topic | Ranked sentence hits with timestamps. Reads or prepares Whisper words once. |
| `expand_transcript` | Grounded related terms | Updated sentence hits around the literal matches. Failure retains the originals. |
| `search_visual_frames` | Visual clause, optionally restricted to speech ranges with a suggested phrase | CLIP frame hits, thumbnails and frame counts. |
| `analyze_audio` | Volume or reaction clause | Ranked energy rises in dB. Reaction searches also need adjacent speech cues. |
| `retrieve_dialogue` | `before` or `after` the original proposed cut | Up to 240 characters of dialogue within a 12-second context window. |

Search text must contain 1–600 characters after trimming. Agent choices use an allowlist of IDs bound to arguments by the application. Unknown IDs, extra fields, repeated tools in a batch and out-of-role requests are rejected. An unavailable planner uses the literal topic or the default guided searches, with fallback calls labeled. An unavailable required search leaves the other evidence visible and prevents export. The job allows at most four retrieval calls and one dialogue lookup per candidate. Auto budgets `3 + 7 × requested clips` model calls and at most two revisions per candidate.

### Resource controls

Independent searches use at most two worker threads. Model decisions and aggregation run on the coordinator. A job runs sequentially on fewer than four logical CPUs. A direct speech and frame search also runs sequentially when either cache is missing to avoid simultaneous heavy model loads. For a manual check, stop the development server and restart from PowerShell with the following commands.

```powershell
$env:CUTPILOT_WORKERS = "1"
npm.cmd run dev
```

Stop the server and run `Remove-Item Env:CUTPILOT_WORKERS` before restarting to restore the default. Individual CPU model libraries can still use multiple threads. The local model request timeout is 150 seconds, audio extraction allows 180 seconds and each thumbnail allows 30 seconds. Native in-process inference cannot be safely interrupted mid-call. The existing three-hour worker limit is the overall backstop.

Run `.venv\Scripts\python -m unittest discover -s tests -p test_tools.py` to exercise actual concurrency with a two-party barrier, forced failures, invalid plans, lookup results, revision limits and sequential execution without downloading models.

## How a cut qualifies

1. The rule-based English router separates clauses and validates modality names and search text. It defaults to transcript retrieval for ambiguous topics. Explicit verbs such as “holds up”, “explains” and “volume rises” help. For manual control, Visual search still lets you choose a frame, Agent team retains its original dialogue workflow and Classic retains its existing selection path.
2. Independent retrieval tools can overlap. The coordinator joins their results in route order before fusion. MiniLM ranks Whisper sentences, CLIP compares frames and the audio detector measures half-second energy changes. Reaction prompts additionally check nearby speech cues. The audio signal cannot reliably distinguish laughter, cheers, music or a louder speaker.
3. Each hit carries a source ID, original timestamps, modality, score and description. Visual hits include thumbnails. MiniLM uses a 0.29 similarity floor with a stricter 0.43 floor for low word overlap, except for explicitly quoted text. CLIP requires at least 0.27 and a score within 0.04 of its best hit. These are heuristic filters. A high score can still describe a different object or topic.
4. A combined match requires every requested modality from one source. The gap is the latest start minus the earliest end, floored at zero. Gaps above eight seconds fail. Each one-based rank contributes `2 / (rank + 1)`. The combined score is `0.75 × mean(rank contributions) + 0.25 × (1 − gap / 8)`. The score ranks candidates and is not a probability. Single-modality matches keep their own ordering.
5. Scout passes the sole eligible moment directly or asks Phi-3 to choose among up to four candidates. The Editor receives only cuts that contain every selected range. The Reviewer receives the transcript context and evidence summaries, including CLIP scores rather than raw images. Revisions use the same constraints. The worker rechecks duration, overlap and evidence after pause refinement. A rejected cut cannot be exported through Auto. If Ollama is unavailable or its call budget is exhausted, a timing fallback is explicitly labeled as unreviewed.

Short appearances can escape frame sampling. A matching sentence may also have no eligible continuous 30–60 second window. A broad topic can match the right discussion but a neighboring image or related sentence. Inspect the thumbnail and the excerpt together. If the image is the main requirement, Visual search allows manual selection.

