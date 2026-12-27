"use client";

import { useRef, useState, useEffect, type FormEvent } from "react";
import {
  WorkflowView,
  type Activity,
  type Evidence,
  type Retrieval,
} from "./workflow";
import {
  ArrowLeft,
  Captions,
  Check,
  ChevronDown,
  CircleHelp,
  Clipboard,
  Clock3,
  Download,
  Flame,
  Lightbulb,
  LoaderCircle,
  MessageCircle,
  Minus,
  Moon,
  Plus,
  Scan,
  Smile,
  Sparkles,
  Sun,
  X,
  Film,
  RectangleVertical,
  Link2,
  Play,
  Scissors,
  ScanEye,
  Keyboard,
  Users,
  FileText,
} from "lucide-react";
import {
  lengths,
  validate,
  sourceId,
  sourceVideo,
  samples,
  type Clip,
  type Settings,
} from "../lib/input";

const visuals = [
  {
    name: "Keyboard",
    icon: Keyboard,
    text: "Find the white keyboard with a mix of white and black keycaps.",
  },
  {
    name: "Close-up",
    icon: ScanEye,
    text: "A close-up of a person wearing headphones.",
  },
  { name: "Gameplay", icon: Play, text: "A victory screen with a scoreboard." },
];
const suggestions = [
  {
    name: "Key insights",
    icon: Lightbulb,
    text: "Find the most thought-provoking insights and surprising ideas in this interview.",
  },
  {
    name: "Funny moments",
    icon: Smile,
    text: "Find the funniest moments, jokes and unexpected punchlines.",
  },
  {
    name: "Hot takes",
    icon: Flame,
    text: "Find controversial opinions, bold predictions and disagreements.",
  },
  {
    name: "Best stories",
    icon: MessageCircle,
    text: "Find the most engaging personal stories with a clear ending.",
  },
];

function Wave({ side }: { side: string }) {
  return (
    <svg
      className={"wave " + side}
      viewBox="0 0 420 180"
      aria-hidden="true"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id={side}>
          <stop stopColor="#ad9bff" stopOpacity=".35" />
          <stop offset=".36" stopColor="#8852ff" stopOpacity=".8" />
          <stop offset=".7" stopColor="#bca6ff" stopOpacity=".48" />
          <stop offset="1" stopColor="#c8bafa" stopOpacity="0" />
        </linearGradient>
      </defs>
      <g stroke={`url(#${side})`} strokeWidth="3.4" strokeLinecap="round">
        <path
          d={Array.from({ length: 70 }, (_, i) => {
            const n = side === "left" ? i : i + 4;
            const h =
              2 +
              (12 +
                49 * Math.exp(-(((i - 21) / 7) ** 2)) +
                27 * Math.exp(-(((i - 38) / 5) ** 2)) +
                26 * Math.exp(-(((i - 4) / 4) ** 2))) *
                (0.16 + 0.84 * Math.abs(Math.sin(n * 17) * Math.cos(n * 4.7)));
            return `M${i * 6} ${(90 - h).toFixed(1)}V${(90 + h).toFixed(1)}`;
          }).join(" ")}
        />
      </g>
    </svg>
  );
}

function formatTime(seconds: number) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}

function Results({ clips }: { clips: Clip[] }) {
  return (
    <div className="clips">
      {clips.map((clip, index) => (
        <article key={clip.url}>
          <video
            controls
            playsInline
            preload="metadata"
            src={clip.url + "#t=0.1"}
            aria-label={`Clip ${index + 1}`}
          />
          <small>
            Clip {index + 1} · {formatTime(clip.start)} – {formatTime(clip.end)}{" "}
            · {Math.round(clip.end - clip.start)}s
          </small>
          <h3>{clip.title}</h3>
          <a
            className="download"
            href={clip.url}
            download={`CutPilot-${index + 1}.mp4`}
          >
            <Download />
            Download MP4
          </a>
        </article>
      ))}
    </div>
  );
}

export default function Home() {
  const [settings, set] = useState<Settings>({
    workflow: "auto",
    url: "",
    prompt: "",
    count: 1,
    length: "30–60 sec",
    layout: "blur",
    subtitles: true,
  });
  const [dark, setDark] = useState(false);
  const [working, setWorking] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState("");
  const [clips, setClips] = useState<Clip[]>([]);
  const [note, setNote] = useState("");
  const [engine, setEngine] = useState("");
  const [events, setEvents] = useState<Activity[]>([]);
  const [evidence, setEvidence] = useState<Evidence>();
  const [retrieval, setRetrieval] = useState<Retrieval>();
  const [rank, setRank] = useState<number>();
  const visual = settings.workflow === "visual";
  const auto = settings.workflow === "auto";
  const [showRun, setShowRun] = useState(false);
  const [restored, setRestored] = useState(false);
  const help = useRef<HTMLDialogElement>(null);
  const urlField = useRef<HTMLInputElement>(null);
  const id = sourceId(settings.url);
  const sample = samples.find((s) => s.id === id);
  useEffect(() => setDark(localStorage.getItem("theme") === "dark"), []);
  useEffect(() => {
    const replay = new URLSearchParams(location.search).get("run");
    if (!replay || !/^[a-f0-9]{32}$/.test(replay)) return;
    const controller = new AbortController();
    fetch(`/api/media/${replay}/workflow.json`, { signal: controller.signal })
      .then((response) => response.json())
      .then(({ job, events, clips, engine, note, evidence, retrieval }) => {
        const length = (Object.keys(lengths) as Settings["length"][]).find(
          (key) => lengths[key].join() === job.bounds.join(),
        );
        set({
          url:
            samples.find((s) => s.id === job.id)?.url ??
            "https://www.youtube.com/watch?v=" + job.id,
          workflow: job.workflow ?? "agents",
          prompt: job.prompt,
          count: job.count,
          length: length ?? "30–60 sec",
          layout: job.layout,
          subtitles: job.subtitles,
        });
        setEvents(events);
        setEvidence(evidence);
        setRetrieval(retrieval);
        setRank(job.visualRank);
        setClips(clips);
        setEngine(engine);
        setNote(note);
        setRestored(true);
        setShowRun(true);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError(
            "This local run has expired or is unavailable. Generate new clips to try again.",
          );
      });
    return () => controller.abort();
  }, []);
  function change(values: Partial<Settings>) {
    set((prev) => ({ ...prev, ...values }));
    setError("");
  }
  async function paste() {
    try {
      change({ url: (await navigator.clipboard.readText()).trim() });
    } catch {
      urlField.current?.focus();
      setError(
        "Clipboard access is unavailable. Paste your link into the field.",
      );
    }
  }
  async function generate(visualRank?: number) {
    const problem = validate(settings);
    if (problem) return setError(problem);
    setWorking(true);
    setRank(visualRank);
    if (!visualRank) setEvidence(undefined);
    setRetrieval(undefined);
    setRestored(false);
    history.replaceState(null, "", location.pathname);
    window.scrollTo(0, 0);
    setEvents([]);
    setShowRun(true);
    setError("");
    setClips([]);
    setStage("Loading video information");
    setNote("");
    setEngine("");
    let finished = false;
    try {
      const response = await fetch("/api/clips", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...settings, visualRank }),
      });
      if (!response.ok || !response.body)
        throw new Error(
          response.status === 409
            ? "A video is already processing. Try again when it finishes."
            : "Could not start generation. Please try again.",
        );
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop()!;
        for (const line of lines) {
          const message = JSON.parse(line);
          if (message.evidence) setEvidence(message.evidence);
          if (message.retrieval) setRetrieval(message.retrieval);
          if (message.event) setEvents((prev) => [...prev, message.event]);
          if (message.error) throw new Error(message.error);
          if (message.stage) setStage(message.stage);
          if (message.engine) setEngine(message.engine);
          if (message.clip) setClips((prev) => [...prev, message.clip]);
          if (message.done) {
            finished = true;
            if (message.replay)
              history.replaceState(null, "", "?run=" + message.replay);
            setNote(message.note || "");
          }
        }
      }
      if (!finished)
        throw new Error("Processing stopped early. Please try again.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not generate clips.");
    } finally {
      setWorking(false);
    }
  }
  return (
    <div className={dark ? "shell dark" : "shell"}>
      <header>
        <div className="brand">
          <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
            <defs>
              <linearGradient id="logo" x2="1" y2="1">
                <stop stopColor="#a270ff" />
                <stop offset="1" stopColor="#5830ed" />
              </linearGradient>
            </defs>
            <path
              fill="url(#logo)"
              d="M3 6C3 2 7 0 10 2L23 9.5 3 21ZM3 25L26.5 11.5 32 15Q36 18 32 21L10 34C7 36 3 34 3 30Z"
            />
          </svg>
          CutPilot
        </div>
        <nav>
          <button onClick={() => help.current?.showModal()}>
            <CircleHelp />
            How it works
          </button>
          <button
            aria-label="Switch theme"
            onClick={() => {
              localStorage.setItem("theme", dark ? "light" : "dark");
              setDark(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </nav>
      </header>
      <main>
        {!showRun ? (
          <>
            <div className="hero">
              <Wave side="left" />
              <Wave side="right" />
              <h1>
                Turn long videos into{" "}
                <span>
                  shorts
                  <svg
                    viewBox="0 0 176 14"
                    preserveAspectRatio="none"
                    aria-hidden="true"
                  >
                    <path
                      d="M2 12Q72 -6 172 6Q176 7 173 9Q95 4 4 14Z"
                      fill="currentColor"
                    />
                  </svg>
                </span>
              </h1>
              <p>
                Paste a YouTube link and describe the moments you want to clip.
              </p>
            </div>
            <form
              className="panel"
              onSubmit={(event: FormEvent) => {
                event.preventDefault();
                void generate();
              }}
            >
              <div className="label">
                <label htmlFor="url">
                  {sample ? "NASA Goddard · " + sample.name : "YouTube link"}
                </label>
                <small>Up to 60 minutes</small>
              </div>
              <div className="field url">
                {sample ? (
                  <Film />
                ) : (
                  <svg
                    viewBox="0 0 28 20"
                    width="24"
                    height="18"
                    aria-hidden="true"
                  >
                    <rect width="28" height="20" rx="5.5" fill="#ff0033" />
                    <path fill="white" d="M11 5.5 19 10 11 14.5Z" />
                  </svg>
                )}
                <input
                  id="url"
                  type="text"
                  inputMode="url"
                  value={settings.url}
                  ref={urlField}
                  onChange={(e) => change({ url: e.target.value })}
                  placeholder="https://www.youtube.com/watch?v=…"
                />
                {settings.url ? (
                  <button
                    type="button"
                    aria-label="Clear link"
                    onClick={() => change({ url: "" })}
                  >
                    <X />
                  </button>
                ) : (
                  <button type="button" className="paste" onClick={paste}>
                    <Clipboard />
                    Paste
                  </button>
                )}
              </div>
              {(!id || sample) && (
                <div className="samples">
                  <small>Try NASA footage</small>
                  {samples.map((s) => (
                    <button
                      type="button"
                      key={s.id}
                      aria-pressed={s === sample}
                      onClick={() =>
                        change({
                          url: s.url,
                          prompt: s.prompt,
                          workflow: "auto",
                          count: 1,
                        })
                      }
                    >
                      {s.name}
                    </button>
                  ))}
                </div>
              )}
              {id && (
                <details>
                  <summary>Preview original video</summary>
                  {sample ? (
                    <video
                      className="samplePreview"
                      controls
                      preload="none"
                      src={sourceVideo(id)}
                    />
                  ) : (
                    <iframe
                      title="Original YouTube video"
                      src={`https://www.youtube-nocookie.com/embed/${id}`}
                      allowFullScreen
                    />
                  )}
                </details>
              )}
              <div className="mode">
                <span>Selection method</span>
                <div>
                  {(["auto", "agents", "visual", "classic"] as const).map(
                    (workflow) => (
                      <button
                        key={workflow}
                        type="button"
                        aria-pressed={settings.workflow === workflow}
                        onClick={() => change({ workflow })}
                      >
                        {workflow === "auto" ? (
                          <Sparkles aria-hidden="true" />
                        ) : workflow === "agents" ? (
                          <Users aria-hidden="true" />
                        ) : workflow === "visual" ? (
                          <ScanEye aria-hidden="true" />
                        ) : (
                          <FileText aria-hidden="true" />
                        )}
                        {workflow === "auto" ? (
                          "Auto"
                        ) : workflow === "agents" ? (
                          "Agent team"
                        ) : workflow === "visual" ? (
                          "Visual search"
                        ) : (
                          "Transcript search"
                        )}
                      </button>
                    ),
                  )}
                </div>
              </div>
              <div className="prompt">
                <label htmlFor="prompt">
                  {visual
                    ? "What appears on screen?"
                    : "What should we look for?"}
                </label>
                <textarea
                  id="prompt"
                  maxLength={600}
                  value={settings.prompt}
                  onChange={(e) => change({ prompt: e.target.value })}
                  placeholder={
                    visual
                      ? "Describe an object, person or scene…"
                      : auto
                        ? "Find where the presenter holds up a keyboard while discussing its price…"
                        : "Find the most thought-provoking parts of this interview…"
                  }
                />
                <div className="chips">
                  {(visual
                    ? visuals
                    : auto
                      ? [
                          {
                            name: "Speech + scene",
                            icon: ScanEye,
                            text:
                              sample?.prompt ??
                              "Find where the presenter holds up a white keyboard while discussing its price.",
                          },
                          {
                            name: "Topic",
                            icon: MessageCircle,
                            text:
                              sample?.name === "Bennu"
                                ? "Find where she talks about meteorites and how their chemistry has changed."
                                : sample
                                  ? "Find the discussion about the atmospheres of planets."
                                  : "Find where they talk about the biggest challenge.",
                          },
                          {
                            name: "Volume spike",
                            icon: Flame,
                            text: "Find a sudden spike in volume.",
                          },
                          ...(sample?.name === "Hubble"
                            ? [
                                {
                                  name: "All three",
                                  icon: Sparkles,
                                  text: "Find where her voice gets louder as she explains how light bends and an animation plays on screen.",
                                },
                              ]
                            : []),
                        ]
                      : suggestions
                  ).map(({ icon: Icon, name, text }) => (
                    <button
                      type="button"
                      key={name}
                      aria-pressed={settings.prompt === text}
                      onClick={() => change({ prompt: text })}
                    >
                      <Icon />
                      {name}
                    </button>
                  ))}
                </div>
              </div>
              <div className="options">
                <div>
                  <div className="setting">
                    <Film />
                    Clips
                  </div>
                  {visual ? (
                    <div className="singleClip">1 per pick</div>
                  ) : (
                    <div className="stepper field">
                      <button
                        type="button"
                        aria-label="Fewer clips"
                        disabled={settings.count <= 1}
                        onClick={() => change({ count: settings.count - 1 })}
                      >
                        <Minus />
                      </button>
                      <output aria-label="Clip count">{settings.count}</output>
                      <button
                        type="button"
                        aria-label="More clips"
                        disabled={settings.count >= 5}
                        onClick={() => change({ count: settings.count + 1 })}
                      >
                        <Plus />
                      </button>
                    </div>
                  )}
                </div>
                <label>
                  <span className="setting">
                    <Clock3 />
                    Duration
                  </span>
                  <span className="select">
                    <select
                      value={settings.length}
                      onChange={(e) =>
                        change({ length: e.target.value as Settings["length"] })
                      }
                    >
                      {Object.keys(lengths).map((l) => (
                        <option key={l}>{l}</option>
                      ))}
                    </select>
                    <ChevronDown />
                  </span>
                </label>
                <label>
                  <span className="setting">
                    <Scan />
                    Layout
                  </span>
                  <span className="select">
                    <select
                      value={settings.layout}
                      onChange={(e) =>
                        change({ layout: e.target.value as Settings["layout"] })
                      }
                    >
                      <option value="blur">Blurred background</option>
                      <option value="crop">Center crop</option>
                    </select>
                    <ChevronDown />
                  </span>
                </label>
                <div>
                  <div className="setting">
                    <Captions />
                    Captions
                  </div>
                  <button
                    type="button"
                    className="toggle"
                    role="switch"
                    aria-label="Captions"
                    aria-checked={settings.subtitles}
                    onClick={() => change({ subtitles: !settings.subtitles })}
                  >
                    <i />
                    {settings.subtitles ? "On" : "Off"}
                  </button>
                </div>
              </div>
              {auto && (
                <p className="visualHint">
                  Describe the topic and what you want to see. Auto can use
                  nearby dialogue to find visuals. Volume changes are optional
                  unless requested.
                  {settings.layout === "crop" &&
                    " Center crop can hide objects at the edges."}
                </p>
              )}
              {visual && (
                <p className="visualHint">
                  Search frames with local CLIP. Pick a match for the agents to
                  turn into a clip.
                  {settings.layout === "crop" &&
                    " Center crop can hide objects at the edges."}
                </p>
              )}
              {error && (
                <p className="error" role="alert">
                  {error}
                </p>
              )}
              <button className="generate" type="submit">
                {visual ? (
                  <>
                    <ScanEye />
                    Search video
                  </>
                ) : (
                  <>
                    <Sparkles />
                    Generate clips
                  </>
                )}
              </button>
            </form>
            <div className="specs">
              <RectangleVertical />
              9:16 vertical <b>·</b> 720p <b>·</b> MP4
            </div>
          </>
        ) : (
          <section>
            <div className="resultTop">
              <h2>
                {visual && !error
                  ? working
                    ? rank
                      ? "Creating your clip"
                      : "Searching video"
                    : clips.length
                      ? "Visual search · Clip ready"
                      : "Visual matches"
                  : working
                    ? "Creating your clips"
                    : error
                      ? "Generation stopped"
                      : auto && !clips.length
                        ? "No matching clips"
                        : restored
                          ? "Saved run"
                          : "Your clips"}
              </h2>
              {!working && (
                <button
                  onClick={() => {
                    setClips([]);
                    setShowRun(false);
                    setRestored(false);
                    history.replaceState(null, "", location.pathname);
                    setError("");
                  }}
                >
                  <ArrowLeft />
                  Back to setup
                </button>
              )}
            </div>
            {settings.workflow === "agents" || visual || auto ? (
              <>
                <WorkflowView
                  key={rank ?? 0}
                  visual={visual}
                  evidence={evidence}
                  retrieval={retrieval}
                  rank={rank}
                  create={generate}
                  events={events}
                  clips={clips}
                  working={working}
                  stage={stage}
                  engine={engine}
                  id={id!}
                  prompt={settings.prompt}
                />
                {note && <p className="runNote">{note}</p>}
              </>
            ) : (
              <div className="panel status">
                {sample ? (
                  <video
                    controls
                    preload="metadata"
                    src={sourceVideo(sample.id)}
                  />
                ) : (
                  <iframe
                    title="Original YouTube video"
                    src={`https://www.youtube-nocookie.com/embed/${id}`}
                    allowFullScreen
                  />
                )}
                <div aria-live="polite">
                  <h3>
                    {working ? <LoaderCircle className="spin" /> : <Check />}
                    {working
                      ? stage
                      : `${clips.length} clip${clips.length === 1 ? "" : "s"} ready`}
                  </h3>
                  <p>{settings.prompt}</p>
                  <small>{engine}</small>
                  {note && <p>{note}</p>}
                </div>
              </div>
            )}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            {(settings.workflow === "classic" ||
              events.some((e) => e.kind === "fallback")) && (
              <Results clips={clips} />
            )}
          </section>
        )}
      </main>
      <dialog ref={help}>
        <div className="resultTop">
          <h2>How it works</h2>
          <button aria-label="Close" onClick={() => help.current?.close()}>
            <X />
          </button>
        </div>
        <h3>
          <Link2 />
          Add your YouTube link
        </h3>
        <p>
          Use a public English-language video you have permission to edit, up to
          60 minutes long.
        </p>
        <h3>
          <Scissors />
          Describe the highlights
        </h3>
        <p>
          Use Auto for a topic, a scene or a rise in volume. Connect actions
          with “while” to find evidence within eight seconds. Audio energy
          cannot identify specific sounds. Agent team and Transcript search keep the
          original topic search options.
        </p>
        <h3>
          <ScanEye />
          Search by appearance
        </h3>
        <p>
          Choose Visual search and describe what you see. Scout compares sampled
          frames with your words. Preview a match and create one clip around it.
          Brief appearances may be missed.
        </p>
        <h3>
          <Play />
          Preview and download
        </h3>
        <p>
          Choose 1–5 clips. Keep this tab open while your computer creates the
          vertical MP4 files. Download your favorites before leaving.
        </p>
      </dialog>
    </div>
  );
}
