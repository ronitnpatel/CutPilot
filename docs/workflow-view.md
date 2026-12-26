# Live workflow view

Show this view in the CutPilot results screen as soon as a run starts. Keep it available beside the finished clips so a viewer can follow how a particular cut was made.

## Screen layout

Place the user's prompt and a plain-language status at the top. Underneath, show the Scout, Editor, Reviewer, and Render stages as connected cards. Highlight the active handoff and label both its direction and purpose. When the Reviewer sends a cut back, show a return arrow labeled **Add the setup**. Keep the reason visible long enough to read and preserve it in the activity feed.

```mermaid
flowchart LR
    S["Scout · Find moments"] -->|Candidate + evidence| E["Editor · Propose a cut"]
    E -->|Proposed timestamps| R["Reviewer · Check the cut"]
    R -->|Revision request| E
    R -->|Weak candidate| S
    R -->|Approved| V["Validate and render"]
    V --> C["Preview and download"]
```

The orchestrator routes the handoffs shown by the arrows. It sends approved cuts through timestamp, duration, and overlap checks before FFmpeg renders them.

Below the cards, show an activity feed for the selected clip candidate. Use one short sentence per event, with the sender, recipient, and source timestamps where available. Clicking a timestamp seeks the source preview. Show proposed and revised ranges on two rows of a shared timeline so the added or removed footage is visible. Put the finished MP4 preview next to the activity on desktop and below it on smaller screens. Keep events labeled so their meaning is clear without relying on color.

### Example recording frame

These sample timestamps illustrate the screen layout.

| Handoff | What the viewer sees |
| --- | --- |
| Scout → Editor | Found a burst of laughter at **12:27**. Check the joke leading into it. |
| Editor → Reviewer | Proposed **12:20 to 12:54**. |
| Reviewer → Editor | **Add the setup.** The line at 12:20 refers to an earlier exchange. |
| Editor → Reviewer | Revised to **12:10 to 12:54**. Added 10 seconds of setup. |
| Reviewer → Render | Approved a **44-second cut**. |
| Render → Results | **Clip ready.** Play or download the MP4. |

## Connect the view to the pipeline

- Stream structured events through the app's existing worker response. Include a sequence number, event kind, sender, recipient, and candidate ID where applicable. Attach source ranges and brief evidence summaries when they help explain a handoff.
- Update the workflow cards and activity feed from those events as they arrive. Preserve event order and keep independent activity for each candidate so overlapping work stays readable.
- Show review requests, rejection, fallback, and render failure as explicit events. Keep the final run history available in the results view. A standalone MiniLM run shows its own search and rendering stages.
- Verify one straight-through run, one revision, and one fallback. Check that the highlighted stage, arrows, timeline, and playable export agree with the recorded events.
