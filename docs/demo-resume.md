# Resume the CutPilot demo recording

The widget demo is complete. See [the 47-second demo with longer caption holds](../exports/CutPilot-Widget-Demo-Readable.mp4) and [the 41-second generated clip](../exports/CutPilot-Agenda-Calendar-Clip.mp4). The run used the exact prompt below and included the discussion near 27:19.

The second demo covers visual search. See [the 51-second keyboard demo](../exports/CutPilot-Keyboard-Visual-Search-Demo.mp4) and [the 47-second generated clip](../exports/CutPilot-Keyboard-Clip.mp4). The prompt was “Find the white keyboard with a mix of white and black keycaps.” The Scout returned the Rainy 75 V2 shot at 13:44.5 as match #3 from 897 indexed frames.

## Input

- YouTube URL https://www.youtube.com/watch?v=I5nGSDF04Ts
- Exact prompt `Find where Marques talks about the widget that he uses`
- Use Agent team, one clip, 30–60 seconds, blurred background.
- Verification only, the Agenda Calendar widget appears around 27:19. Never include the product name or timestamp in the search prompt.

## Recording and editing

1. Start CutPilot locally with a fresh setup screen. Paste the URL, type the exact prompt, show the settings and click Generate clips.
2. Capture the real Orchestrator, Scout, Editor, Reviewer and Render handoffs. Scroll as needed to show decisions and any revisions.
3. After generation, check the actual clip against the reference. Open the generated clip fullscreen and play through the relevant discussion. Stop shortly afterward.
4. Aim for 20–30 seconds, with longer allowed. Speed up idle processing and add a visible fast-forward indicator. Return to normal speed for key decisions and the final clip. Preserve audio during the relevant discussion.
5. Verify playback, audio and the relevant moment. Save the demo and generated clip in exports. If the search misses the reference, report it and do not fabricate a successful result.

## On-screen explanations

- Add short captions explaining the current feature or action. Examples include “Scout finds relevant passages,” “Editor chooses clip boundaries,” “Reviewer checks context,” and “Render exports the vertical clip.” Match captions to the actual recorded decisions.
- Keep each caption on screen for roughly 2–4 seconds, allowing longer for longer text. Use subtle fades and a consistent font.
- Reserve space outside the app content and fullscreen video for captions where possible. Use a clean lower margin or side panel with a solid or translucent high-contrast background, generous padding and readable text at the final video size.
- Keep captions clear of controls, agent decisions, thumbnails, faces and existing subtitles. Reposition them when necessary. Avoid covering the relevant widget during playback.
- Show a small, clearly readable fast-forward indicator during accelerated processing and remove it when normal speed resumes.
- Review the final export at typical viewing size to check contrast, reading time and unobstructed content.

## Agent highlights and progress

- Briefly zoom in on the active agent and subtly highlight the handoff arrow as the decision appears. Return to the full workflow view between highlights so the sequence stays clear.
- Show progress during long processing periods with a small fast-forward indicator displaying the actual speed multiplier, such as 8×. Return to normal speed for meaningful decisions and revisions. Use real progress information where available.
- Place short explanatory captions in a dedicated strip below the app footage. Add space to the video canvas for the strip so the interface stays fully visible. Keep the same approach during fullscreen clip playback, away from existing subtitles.

Existing recording helper .cutpilot/record.mjs records a previous visual-search replay. Adapt it for this fresh Agent team run and fullscreen playback. The app normally runs at http://127.0.0.1:3000 with npm.cmd run dev. Ollama may be needed for agent decisions.
