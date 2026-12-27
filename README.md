# CutPilot

CutPilot turns a YouTube video and a plain-English request into captioned, 30–60 second vertical clips. I built it to find both **what people say** and **what appears on screen**. The local workflow runs on CPU and shows the evidence, edits and review decisions behind each clip.

[Demos](#demos) · [Evaluation and benchmarks](#evaluation-and-benchmarks) · [Agent workflow](#how-the-ai-agents-work) · [Reproduce the benchmark](evaluation/README.md#reproduce)

## Demos

### Topic Search · From a Transcript Match to a Finished Clip

**Prompt** · “Find where Marques talks about the widget that he uses”

The Scout finds the relevant dialogue, the Editor adjusts the cut, and the Reviewer approves it. The 41-second export includes Marques discussing the Agenda Calendar widget around **27:19** in the source.

https://github.com/user-attachments/assets/e7fd2989-81de-49f9-b6bc-841309eb4634

[**Open the Topic Search video** · 47 seconds](https://github.com/user-attachments/assets/e7fd2989-81de-49f9-b6bc-841309eb4634)

### Visual Search Demo

**Prompt** · “Find the white keyboard with a mix of white and black keycaps.”

The Scout searches **897 sampled frames** from a 29:53 video and returns three ranked thumbnails. The demo selects **match #3 at 13:44.5**, where the host is holding the Rainy 75 V2. The Editor compares five cuts around that frame, and the Reviewer approves a 47-second clip that includes the selected shot.

https://github.com/user-attachments/assets/129b9aed-775a-4c96-8657-1bcb77c153d7

[**Open the Visual Search video** · 51 seconds](https://github.com/user-attachments/assets/129b9aed-775a-4c96-8657-1bcb77c153d7)

## Evaluation and benchmarks

I tested 30 prompts on four NASA interviews. I checked spoken targets against source audio and publisher captions, labeled visual shots from frames and kept the answers out of model inputs.

| Approach | Hit Rate@1 | Hit Rate@3 | Mean search time |
| --- | ---: | ---: | ---: |
| MiniLM · spoken | **14/19 (74%)** | 15/19 (79%) | 0.40 s |
| Scout → Editor → Reviewer · spoken | 11/19 (58%) | One cut | 22.38 s |
| CLIP · visual | 6/8 (75%) | 6/8 (75%) | 0.76 s |

**MiniLM found more spoken targets and ran faster.** The Reviewer accepted all 16 completed positive drafts unchanged, adding 9.12 seconds on average. Both spoken paths correctly returned nothing for only one of three absent topics.

Spoken times cover all 22 requests after transcription. CLIP times cover eight cached repeats. The small CPU benchmark measures selection before export. [See the timeline chart, scoring rules and failure cases](evaluation/README.md) · [Reproduce the run](evaluation/README.md#reproduce)

## How the AI agents work

```mermaid
flowchart LR
    UI[Next.js] --> Worker[Python orchestrator]
    Worker -->|Topic| Speech[Whisper + MiniLM]
    Speech --> Scout[Scout]
    Worker -->|Visual| Vision[CLIP]
    Vision --> Choice[Viewer picks a frame]
    Scout --> Editor
    Choice --> Editor
    Editor --> Reviewer
    Reviewer -->|Revise| Editor
    Reviewer -->|Approve| Render[Validate and render]
    Speech -.->|Topic fallback| Render
    Render --> MP4[Vertical MP4]
```

| Role | What it does |
| --- | --- |
| **Orchestrator** | Routes requests, validates decisions, records handoffs for replay and sends approved times to the renderer. |
| **Scout** | In Topic Search, the LLM chooses among transcript candidates with audio cues. In Visual Search, the viewer picks a CLIP-ranked thumbnail. |
| **Editor** | Compares cuts for setup and ending. Every proposed visual cut must contain the chosen frame. |
| **Reviewer** | Reads adjacent dialogue and approves, rejects or requests a specific boundary change. |
| **Render** | FFmpeg exports the clip with the chosen layout and captions. |

The [LLM roles](pipeline/agents.py) share Phi-3 Mini through Ollama. Each receives role-specific instructions and a JSON schema restricting its choices. For one requested clip, the orchestrator allows eight model calls and up to two revision rounds per candidate. If no spoken cut passes review, the worker can return a clearly labeled MiniLM fallback.

## AI engineering

| Capability | Implementation |
| --- | --- |
| **Speech recognition and semantic retrieval** | Faster Whisper produces word-level timestamps. MiniLM compares the request with transcript passages, and the pipeline builds candidate cuts around sentence breaks. Audio energy changes provide an additional signal for reaction-heavy highlights. [Transcription](pipeline/transcribe.py) · [Retrieval](pipeline/selection.py) |
| **Vision-language retrieval** | Quantized CLIP ViT-B/32 runs with ONNX Runtime. It embeds overlapping crops from frames sampled every two seconds, shortlists distinct moments by cosine similarity, and reranks nearby frames at half-second intervals and multiple scales. Frame embeddings are cached for repeat searches. [Visual search pipeline](pipeline/vision.py) |
| **Review and verification** | The Reviewer checks dialogue context and can approve, reject, or request a revision. The worker validates model choices and checks clip duration, overlap for dialogue highlights, and inclusion of the selected frame for visual clips. [Orchestration and validation](pipeline/main.py) |
| **Observable agent decisions** | Next.js streams progress and handoffs from the Python worker. The UI shows evidence thumbnails, draft and export timelines, and the selected frame marker. Saved runs support replaying the handoffs from the actual job. [Workflow UI](app/workflow.tsx) · [Streaming API](app/api/clips/route.ts) |
| **Automated video rendering** | FFmpeg produces 720 × 1280 vertical MP4s with timed captions. Users can keep the source frame over a blurred background or use a center crop. [Rendering pipeline](pipeline/render.py) |

## Verification

- [Evaluation tests](tests/test_evaluation.py) check ranking, timing tolerance, metric denominators and first-draft capture.
- [Agent tests](tests/test_agents.py) exercise approval, rejection, revision, and model-response validation.
- [Visual search tests](tests/test_vision.py) cover frame ranking, duplicate suppression, and preservation of the selected frame during revisions.
- The [visual search browser test](tests/visual-browser.mjs) checks the keyboard timestamp **after retrieval**, then verifies clip generation and replay in Chrome.
