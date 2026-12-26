# CutPilot

CutPilot turns a YouTube video and a plain-English request into captioned, 30–60 second vertical clips. I built it to find both **what people say** and **what appears on screen**. It combines speech recognition, semantic retrieval, and vision-language embeddings with a local LLM workflow that scouts moments, edits cuts, and reviews the result before export. The interface shows the evidence, decisions, and handoffs as they happen.

## Demos

### Topic Search · From a Transcript Match to a Finished Clip

**Prompt** · “Find where Marques talks about the widget that he uses”

The Scout finds the relevant dialogue, the Editor adjusts the cut, and the Reviewer approves it. The 41-second export includes Marques discussing the Agenda Calendar widget around **27:19** in the source.

[![Watch the spoken moment search demo. The Scout hands a passage to the Editor, the Reviewer evaluates the cut, and Marques discusses the widget.](docs/demos/spoken-moment-search.gif)](docs/demos/spoken-moment-search.mp4)

[**Watch the full spoken moment search demo with audio** · 47 seconds](docs/demos/spoken-moment-search.mp4)

### Visual Search Demo

**Prompt** · “Find the white keyboard with a mix of white and black keycaps.”

The Scout searches **897 sampled frames** from a 29:53 video and returns three ranked thumbnails. The demo selects **match #3 at 13:44.5**, where the host is holding the Rainy 75 V2. The Editor compares five cuts around that frame, and the Reviewer approves a 47-second clip that includes the selected shot.

[![Watch the visual search demo. Ranked thumbnails lead to the selected keyboard frame and a finished vertical clip.](docs/demos/visual-search.gif)](docs/demos/visual-search.mp4)

[**Watch the full visual search demo with audio** · 51 seconds](docs/demos/visual-search.mp4)

## How the AI agents work

The workflow breaks clip creation into discrete decisions. The Scout finds the moment, the Editor decides where the clip should begin and end, and the Reviewer checks whether the cut works on its own.

| Role | What it does |
| --- | --- |
| **Orchestrator** | Routes the request through the workflow, validates decisions, sends revision requests back to the Editor, and passes the final time range to Render. It records each handoff for the live activity view and replay. |
| **Scout** | In **Topic Search**, it uses transcript matches and audio cues to shortlist passages, then asks the local LLM to select the best candidate. In **Visual Search**, CLIP ranks frames against the prompt and the viewer chooses a thumbnail to send to the Editor. |
| **Editor** | Compares candidate start and end times to find a cut with enough setup and a clear ending. For a visual match, every proposed cut includes the selected frame. |
| **Reviewer** | Checks whether the selected dialogue makes sense on its own by considering what comes before and after. It can approve the cut, reject it, or ask the Editor to adjust the boundaries for another review. |
| **Render** | Uses FFmpeg to turn the validated time range into a vertical MP4 with the selected layout and captions. This stage handles media processing. |

The LLM roles share a local Phi-3 Mini model through Ollama. Each call gets role-specific instructions and a JSON schema that limits the response to the choices the worker can act on. [Agent workflow](pipeline/agents.py)

## AI engineering

| Capability | Implementation |
| --- | --- |
| **Speech recognition and semantic retrieval** | Faster Whisper produces word-level timestamps. MiniLM compares the request with transcript passages, and the pipeline builds candidate cuts around sentence breaks. Audio energy changes provide an additional signal for reaction-heavy highlights. [Transcription](pipeline/transcribe.py) · [Retrieval](pipeline/selection.py) |
| **Vision-language retrieval** | Quantized CLIP ViT-B/32 runs with ONNX Runtime. It embeds overlapping crops from frames sampled every two seconds, shortlists distinct moments by cosine similarity, and reranks nearby frames at half-second intervals and multiple scales. Frame embeddings are cached for repeat searches. [Visual search pipeline](pipeline/vision.py) |
| **Multi-agent orchestration** | A Python orchestrator routes the Scout, Editor, and Reviewer roles through a shared Phi-3 Mini model served by Ollama. Each role receives task-specific context and makes a schema-constrained choice from valid candidates or actions. [Agent workflow](pipeline/agents.py) |
| **Review and verification** | The Reviewer checks dialogue context and can approve, reject, or request a revision. The worker validates model choices and checks clip duration, overlap for dialogue highlights, and inclusion of the selected frame for visual clips. [Orchestration and validation](pipeline/main.py) |
| **Observable agent decisions** | Next.js streams progress and handoffs from the Python worker. The UI shows evidence thumbnails, draft and export timelines, and the selected frame marker. Saved runs support replaying the handoffs from the actual job. [Workflow UI](app/workflow.tsx) · [Streaming API](app/api/clips/route.ts) |
| **Automated video rendering** | FFmpeg produces 720 × 1280 vertical MP4s with timed captions. Users can keep the source frame over a blurred background or use a center crop. [Rendering pipeline](pipeline/render.py) |

## Verification

- [Agent tests](tests/test_agents.py) exercise approval, rejection, revision, and model-response validation.
- [Visual search tests](tests/test_vision.py) cover frame ranking, duplicate suppression, and preservation of the selected frame during revisions.
- The [visual search browser test](tests/visual-browser.mjs) checks the keyboard timestamp **after retrieval**, then verifies clip generation and replay in Chrome.
