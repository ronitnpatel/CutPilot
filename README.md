

https://github.com/user-attachments/assets/30ed3037-381c-491f-b168-2b2e7f147b87

# CutPilot

CutPilot turns a YouTube video and a natural language request into captioned vertical clips, so users can find and share specific moments in long videos. I built it as a **multimodal AI system** that searches dialogue, on-screen visuals, and audio cues, runs independent searches in parallel, and uses a **multi-agent workflow** to select, edit, and review each clip. The interface shows the supporting evidence and lets viewers replay agent decisions and inspect tool timings.

[Architecture](#architecture) · [Multimodal search](#multimodal-search) · [AI agents](#ai-agents-and-parallel-execution) · [Benchmarks](#evaluation-and-benchmarks) · [Repository structure](#repository-structure)

## Demo video

### Multimodal AI walkthrough · 2:51

Follow a live Hubble search through multimodal retrieval, parallel tool execution, temporal evidence fusion, and the Scout, Editor, and Reviewer agents. The walkthrough uses on-screen explanations and focus highlights.

[![CutPilot Hubble multimodal walkthrough](docs/demos/hubble-multimodal.png)](docs/demos/hubble-multimodal.mp4)

[**Open the Hubble walkthrough** · 2 minutes 51 seconds](docs/demos/hubble-multimodal.mp4)

### Earlier demos

https://github.com/user-attachments/assets/e7fd2989-81de-49f9-b6bc-841309eb4634

[**Open the Topic Search video** · 47 seconds](https://github.com/user-attachments/assets/e7fd2989-81de-49f9-b6bc-841309eb4634)

https://github.com/user-attachments/assets/129b9aed-775a-4c96-8657-1bcb77c153d7

[**Open the Visual Search video** · 51 seconds](https://github.com/user-attachments/assets/129b9aed-775a-4c96-8657-1bcb77c153d7)

## Architecture

The Auto workflow routes a request to the relevant retrieval tools, aligns their evidence on the source timeline, and hands the strongest moments to the editing agents.

```mermaid
flowchart TD
    Input["YouTube video + plain-English request"] --> Router["Ingest video and route the request"]
    Router --> Speech["Transcript · Whisper + MiniLM"]
    Router --> Vision["Visual frames · CLIP"]
    Router --> Audio["Audio · energy changes"]
    Speech -.->|Guided visual search| Vision
    Speech --> Fusion["Align timestamps and rank evidence"]
    Vision --> Fusion
    Audio --> Fusion
    Fusion --> Scout["Scout selects a moment"]
    Scout --> Editor["Editor proposes clip boundaries"]
    Editor --> Reviewer["Reviewer checks the cut"]
    Reviewer -->|Request revision| Editor
    Reviewer -->|Approve| Export["Validate and render with FFmpeg"]
    Export --> Clip["Captioned vertical MP4"]
```

## Multimodal search

| Signal | How it works |
| --- | --- |
| **Transcript** | Faster Whisper produces word-level timestamps. MiniLM embeddings rank passages by semantic similarity to the request. |
| **Visual** | Quantized CLIP ViT-B/32 matches text against sampled frames and reranks nearby frames for a more precise timestamp. For requests that describe a spoken topic with an illustration, the transcript can guide the frame search. |
| **Audio** | A lightweight audio detector measures short-window energy changes. Reaction-oriented searches can combine volume cues with nearby dialogue. |

**Temporal evidence fusion** brings these signals together. Auto ranks compatible hits from the same source using each hit's retrieval rank and how close the hits are in time. For example, a request about Hubble can combine the explanation of bending starlight, the lensing animation, and a rise in soundtrack volume in one clip. [Auto search walkthrough](docs/auto-search.md)

## AI agents and parallel execution

| Role | Responsibility |
| --- | --- |
| **Scout** | Selects a moment from ranked evidence. For guided searches, it can choose follow-up tools such as transcript expansion or optional audio analysis. |
| **Editor** | Chooses clip boundaries that preserve the selected evidence. It can request adjacent dialogue before choosing the final boundaries. |
| **Reviewer** | Checks the proposed cut, surrounding dialogue, and evidence summaries. It can approve the cut or send specific revision feedback to the Editor. |

The **Python orchestrator** dispatches independent retrieval tools concurrently through a worker pool. Searches that depend on earlier evidence run in order. For example, when the transcript guides a frame search, the orchestrator uses the speech timestamps to tell CLIP where to look. It then merges the tool results and coordinates the Scout → Editor → Reviewer handoffs. [Tool dispatcher](pipeline/tools.py) · [Agent workflow](pipeline/agents.py) · [Auto orchestration](pipeline/auto.py)

## AI engineering

- **Local inference and structured outputs.** Ollama serves Phi-3 Mini for agent decisions, and ONNX Runtime runs retrieval models. JSON schemas and allowlisted tool choices keep model decisions within the job's permitted actions. [Agents](pipeline/agents.py) · [Tool dispatcher](pipeline/tools.py)
- **Validation and video export.** The pipeline checks clip duration and evidence coverage during selection and after boundary refinement. FFmpeg exports a 720 × 1280 MP4 with timed captions and a choice of blurred background or center crop. [Orchestration](pipeline/main.py) · [Rendering](pipeline/render.py)
- **Observability and replay.** The Next.js interface streams agent handoffs, tool calls, and timing data from the Python worker. Viewers can inspect evidence thumbnails and timestamps, see which searches overlapped, and replay a saved workflow. [Workflow UI](app/workflow.tsx) · [Streaming API](app/api/clips/route.ts)

## Evaluation and benchmarks

### Retrieval quality

The evaluation used annotated searches from NASA's Hubble and Bennu interviews.

| Metric | Auto | Single-modality baseline |
| --- | ---: | --- |
| Every required cue in the first cut | **8/8 (100%)** | — |
| Spoken target in the first cut | **7/7 (100%)** | Transcript Search · 7/7 (100%) |
| Visual target in the first cut or frame | **6/6 (100%)** | Visual Search · 5/6 (83%) |
| Correct modality routing | **10/10 (100%)** | — |

### Parallel retrieval latency

| Search | One worker median | Two workers median | Latency reduction |
| --- | ---: | ---: | ---: |
| Hubble transits | 1.32 s | 1.18 s | **10%** |
| Bennu size comparison | 2.63 s | 2.05 s | **22%** |
| Hubble lensing with a volume rise | 1.94 s | 1.24 s | **36%** |

The timing comparison used three warm runs per worker setting on the same CPU. Both settings returned the same top evidence timestamps for each search.

### DeepEval dialogue quality

The G-Eval judge checks whether the spoken explanation is complete and clear. Its decisions agreed with source review on **3/3 pilot cases**.

| Passing example | G-Eval score (0–1) | Passing threshold |
| --- | ---: | ---: |
| Hubble gravity explanation | **0.80** | 0.70 |
| Bennu size comparison | **0.70** | 0.70 |

[Benchmark methodology, results, and reproduction steps](evaluation/multimodal.md)

## Repository structure

```text
CutPilot/
├── app/          Next.js UI, workflow replay, and streaming clip and media APIs
├── pipeline/     Python ingestion, multimodal retrieval, orchestration, agents, and export
├── lib/          Shared TypeScript types and input validation
├── evaluation/   Annotated queries, benchmark runners, scoring, and DeepEval rubric
├── tests/        Pipeline, routing, concurrency, input validation, and browser checks
└── docs/         Workflow walkthroughs, implementation notes, and demo guides
```
