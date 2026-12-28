# CutPilot demo script

**Target runtime** · 1:27  
**Narrator** · Voice B, the friendly, slightly brisk male voice from the samples. Record at a natural pace and save the last seven seconds for playback.  
**Source** · [NASA Goddard's Hubble interview with Padi Boyd](https://svs.gsfc.nasa.gov/12299/). Paste the NASA page URL directly and fetch the original interview during the recording. CutPilot's NASA sample path reads the source from disk, so the fetch is a separate setup step before clicking **Generate clips**.

**Paste this link**

```text
https://svs.gsfc.nasa.gov/12299/
```

**Type this prompt exactly**

```text
Find where her voice gets louder as she explains how light bends and an animation plays on screen.
```

**Output settings** · Auto · 1 clip · 30–60 sec · Blurred background · Captions On

## Shot list and voiceover

| Demo time | What to do on screen | Voiceover |
| --- | --- | --- |
| 0:00–0:12 | Start on a clean setup screen. Paste the NASA link into the link field, then type the prompt on camera. Speed up the typing if needed and hold on the completed prompt so it can be read. | “I’ll paste in a NASA Hubble interview and describe the moment I want. I’m looking for an explanation of how light bends, with an animation and a rise in volume.” |
| 0:12–0:23 | Show the live NASA source fetch briefly with its speed labeled. Back in CutPilot, move across the **Selection method** choices and click **Auto**. Scroll to the output settings and click **Generate clips**. | “Visual search and Transcript search are available for targeted requests. I’ll use Auto here and generate one vertical clip, thirty to sixty seconds, with captions and a blurred background.” |
| 0:23–0:36 | Keep the first live handoff in view. As **Tool calls** populate, open **Check audio levels** briefly. Point to the overlap with **Search spoken words**, then to **Search video frames** when it appears. Speed up processing waits so the changes stay visible. | “The orchestrator runs the transcript search and audio analysis in parallel. You can see the overlap in Tool calls. The frame search then uses the dialogue timestamps to narrow down where it looks.” |
| 0:36–0:54 | Scroll to **Selected evidence** when it appears. Keep **How the evidence lines up** and its three tracks in view. Move the cursor across each track as it is named, keeping the workflow on screen. | “Here’s what CutPilot found: dialogue about bending starlight, a matching animation, and a rise in the overall audio level. Temporal fusion ranks combinations using the strength of each match and how close they land on the source timeline.” |
| 0:54–1:11 | Scroll down to **Activity** during the run and show the Scout-to-Editor handoff, the proposed boundaries, and the Reviewer’s decision as they arrive. If an event lands while the evidence panel is in view, scroll to its entry in the same live feed. Show revision feedback only if it occurred. | “Three AI agents handle the edit. Scout picks the moment. Editor sets the clip boundaries around the evidence. Reviewer checks the cut against the request and can send it back for revision. The orchestrator then hands the approved cut to the renderer.” |
| 1:11–1:20 | Once the new clip appears, show the vertical player and **Download MP4**. Use the export’s own playback controls to seek just before the matched animation, then switch to a larger view. | “The result is a captioned clip that keeps the explanation and the animation together. Let’s watch the moment it found.” |
| 1:20–1:27 | Play about seven seconds of the generated clip at normal speed. Start just before the light-bending animation so its appearance and the relevant subtitle land within the excerpt. Hold on the animation long enough to read the subtitle. | No voiceover. Let the clip demonstrate the match. |

## Live capture setup

- Start in a dedicated checkout with a fresh browser session and an empty `.cutpilot` data directory. Have the app dependencies and model weights installed. Generate the source copy, transcript, frame index, audio results, agent activity, and clip during this one take.
- With the recording running and the prompt entered, run the command below from the demo checkout. It downloads and checks only the NASA source. Return to the browser after it finishes and then click **Generate clips**.

```powershell
.venv\Scripts\python.exe -c "import json; from evaluation.run import CACHE, DATA, source_file; video=json.loads(DATA.read_text(encoding='utf-8'))['videos']['hubble']; print(source_file(CACHE/'hubble', video))"
```

## Recording and edit notes

- Use one continuous screen capture from the pasted link through final playback. Preserve the order of the run in the edit and use the actual speed multiplier on screen during accelerated sections. Keep the narration, evidence and Activity holds, and final excerpt at normal speed.
- After capture, verify that the take shows all three evidence signals, the measured overlap, the Reviewer’s approval, and the animation in the fresh export. Use the source and clip timestamps from that take for the playback cue.
- Caption the narration in a dedicated strip below the app recording. During playback, keep the generated clip's own subtitles visible. Use the clip dialogue only if it is clear and free of music, otherwise rely on the clip subtitles.
