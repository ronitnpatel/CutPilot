# CutPilot implementation plan

CutPilot runs locally and will be demonstrated through a GitHub repository, a recorded walkthrough, and example outputs. Changes should fit the CPU-based workflow and preserve a usable path without an API key.

## 1. Build a highlight evaluation set

- Choose a few shareable sources covering speech-led content and recorded streams. Include a joke with a spoken setup, an audible reaction, a visual moment with little dialogue, and a prompt with no clear match.
- Mark a few acceptable highlight ranges per prompt. For humor, also note whether the setup, payoff, and reaction fit in the clip. Multiple timestamps can be valid for the same prompt.
- Save the current MiniLM results as a baseline. Compare prompt relevance, boundary quality, duplicate moments, and processing time on the same sources and machine.

## 2. Expand to recorded streams and general videos

- Use the existing YouTube link input and 60-minute source limit for recorded streams. Add a stream-friendly prompt such as “Find the funniest moments with enough setup to make sense on their own.”
- Combine transcript matches with audio cues such as laughter or sudden changes in vocal energy. Treat those cues as evidence for ranking. Loud gameplay, music, and alerts can produce similar signals.
- Keep the setup, payoff, and brief reaction together where possible. Preserve the selected duration and non-overlap rules. Verify a near-hour recording through the full local pipeline and record the processing time.
- Add sampled-frame inspection around promising moments in a later pass. Evaluate visual-only events separately, since they may require visual candidate discovery across the recording.

## 3. Add a multi-agent editing workflow

| Role | Responsibility |
| --- | --- |
| Scout agent | Searches the transcript and audio cues for candidates that fit the prompt. Returns candidate timestamps and the evidence for each. |
| Editor agent | Inspects nearby dialogue and pauses to propose cuts that include the setup, payoff, and relevant reaction. |
| Reviewer agent | Checks the proposed cuts against the prompt and available evidence. Returns an approval, a targeted revision request, or a rejection. |
| Orchestrator | Runs the workflow in Python. Routes messages by candidate ID, tracks revisions, validates approved cuts, and hands the final list to the existing renderer. |

- Pass structured messages with candidate IDs, source timestamps, evidence references, and specific revision requests. If the Reviewer flags a missing setup, the Orchestrator sends the Editor that feedback. The Editor can inspect an earlier interval and resubmit a revised cut. If the evidence is weak, the Orchestrator can ask the Scout for another candidate.
- Start with up to two revision rounds per candidate and a per-run model-call budget. Stop when enough cuts pass review, candidates run out, or the budget is reached. If the agent workflow fails or produces no usable cuts, offer the existing MiniLM results and label which workflow produced them.
- Verify source bounds, duration, and overlap in code. The Orchestrator passes validated timestamps and clip settings to FFmpeg and returns playable MP4s through the existing preview and download flow.
- Start with one model shared across the three roles and give each role its own instructions and tool access. Benchmark a small local model on the target machine before committing to it. The optional Groq integration can support a comparison when configured.
- Compare the multi-agent workflow with MiniLM and with the same model running without reviewer feedback. Measure prompt relevance, setup and payoff coverage, processing time, and how often a revision improves a cut.

## 4. Visualize the workflow in CutPilot

- Build the [live workflow view](workflow-view.md) alongside the orchestrator. Show agent handoffs, review feedback, and revised timestamps from actual run events.
- Keep the activity feed with the finished clips so the demo can pause on a decision and then play the result.

## 5. Show the work on GitHub

- Demonstrate a recorded stream with a humor prompt. Show the proposed cut, the Reviewer's feedback, and the Editor's revised timestamps, then play the exported clip. Display a brief decision log with evidence timestamps.
- Include the evaluation method, baseline comparison, processing times, and one documented failure case. Keep sample prompts, timestamps, and attribution alongside each result.
- Follow the [demonstration plan](demo-plan.md) for recording and publishing examples.
