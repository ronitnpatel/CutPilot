import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowLeft,
  Search,
  Scissors,
  ScanEye,
  Film,
  Check,
  LoaderCircle,
  Workflow,
  Download,
  Play,
  RotateCcw,
} from "lucide-react";
import type { Clip } from "../lib/input";
import "./workflow.css";

export type Activity = {
  seq: number;
  sender: string;
  recipient: string;
  message: string;
  kind: string;
  candidate: number | null;
  start?: number;
  end?: number;
  choices?: { start: number; end: number }[];
};

export type Evidence = {
  frames: number;
  shortlist: number;
  duration: number;
  matches: { time: number; score: number; image: string }[];
};

function time(s: number) {
  return [Math.floor(s / 60), Math.floor(s % 60)]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}

const roles = [
  { name: "Scout", action: "Find moments", Icon: Search },
  { name: "Editor", action: "Set boundaries", Icon: Scissors },
  { name: "Reviewer", action: "Check context", Icon: ScanEye },
  { name: "Render", action: "Export MP4", Icon: Film },
];

function Timeline({
  events,
  seek,
  anchor,
}: {
  events: Activity[];
  seek: (s: number) => void;
  anchor?: number;
}) {
  const versions = events.filter(
    (e) =>
      e.start !== undefined &&
      (e.sender === "Scout" || e.sender === "Editor" || e.kind === "render"),
  );
  if (!versions.length) return null;
  const min = Math.min(...versions.map((e) => e.start!)) - 2;
  const span = Math.max(...versions.map((e) => e.end!)) + 2 - min;
  return (
    <div className="timeline">
      {anchor !== undefined && (
        <small className="markerKey">Selected frame · {time(anchor)}</small>
      )}
      {versions.map((e, i) => (
        <button key={e.seq} onClick={() => seek(e.start!)}>
          <span>
            {e.kind === "render"
              ? "Export"
              : e.sender === "Scout"
                ? "Scout"
                : i > (anchor === undefined ? 1 : 0)
                  ? "Revision " + (i - (anchor === undefined ? 1 : 0))
                  : "Draft"}
          </span>
          <span className="track">
            <i
              style={{
                left: ((e.start! - min) * 100) / span + "%",
                width: ((e.end! - e.start!) * 100) / span + "%",
              }}
            />
            {anchor !== undefined && (
              <b style={{ left: ((anchor - min) * 100) / span + "%" }} />
            )}
          </span>
          <span>
            {time(e.start!)} – {time(e.end!)}
          </span>
        </button>
      ))}
    </div>
  );
}

export function WorkflowView({
  events,
  clips,
  working,
  stage,
  engine,
  id,
  prompt,
  visual,
  evidence,
  rank,
  create,
}: {
  events: Activity[];
  clips: Clip[];
  working: boolean;
  stage: string;
  engine: string;
  id: string;
  prompt: string;
  visual: boolean;
  evidence?: Evidence;
  rank?: number;
  create: (rank: number) => void;
}) {
  const [preview, setPreview] = useState(rank ?? 1);
  const [pin, setPin] = useState<number | null>(null);
  const [position, setPosition] = useState<number | null>(null);
  const feed = useRef<HTMLDivElement>(null);
  const player = useRef<HTMLVideoElement>(null);
  const candidates = Array.from(
    new Set(events.flatMap((e) => (e.candidate ? [e.candidate] : []))),
  );
  const last = events.at(-1);
  const fallback = events.some((e) => e.kind === "fallback");
  const current =
    pin ??
    (fallback
      ? null
      : working
        ? last?.candidate
        : (clips[0]?.candidate ?? last?.candidate)) ??
    null;
  const activeEvents = events.filter((e) => e.candidate === current);

  const clip = current ? clips.find((c) => c.candidate === current) : undefined;
  const isLive = working && current === last?.candidate;
  const steps =
    fallback && !current
      ? [{ name: "MiniLM", action: "Semantic search", Icon: Search }, roles[3]]
      : roles;

  const [replay, setReplay] = useState<number | null>(null);
  const visible =
    replay === null ? activeEvents : activeEvents.slice(0, replay);
  const handoff = visible.at(-1);
  const playing = replay !== null;
  const focus = evidence?.matches[preview - 1];
  const anchor = rank ? evidence?.matches[rank - 1]?.time : undefined;
  const showChoice = !playing || visible.some((e) => e.kind === "selected");
  const showEvidence =
    evidence && (!playing || visible.some((e) => e.kind === "ranked"));
  const showClip =
    clip && position === null && (!playing || handoff?.kind === "ready");
  const latestCut = visible.findLast((e) => e.start !== undefined);
  const edit = visible.findLast((e) => e.choices?.length);
  const choose = !working && !playing && (!clip || preview !== rank);
  useEffect(() => {
    if (feed.current)
      feed.current.scrollTop =
        playing || working ? feed.current.scrollHeight : 0;
  }, [visible.length, current, replay, working]);
  useEffect(() => {
    if (replay === null) return;
    const timer = setTimeout(
      () => setReplay(replay >= activeEvents.length ? null : replay + 1),
      2300,
    );
    return () => clearTimeout(timer);
  }, [replay, activeEvents.length]);
  function select(candidate: number | null) {
    setPin(candidate);
    setPosition(null);
    setReplay(null);
  }
  const returning =
    handoff?.kind === "revision" || handoff?.kind === "rejected";
  return (
    <div className="studio">
      <div className="requestLine">
        <div>
          <small>Your request</small>
          <p>{prompt}</p>
        </div>
        {engine && <small>{engine}</small>}
      </div>
      <div className="panel flow">
        <div className="flowTitle">
          <h3>
            <Workflow />
            Orchestrator
          </h3>
          <span role="status">
            {working && <LoaderCircle className="spin" />}
            {playing
              ? "Replaying handoffs"
              : working
                ? last?.message === stage
                  ? "Working"
                  : stage
                : visual && !rank && evidence
                  ? "Choose a match"
                  : clips.length
                    ? clips.length + " ready"
                    : "Run ended"}
          </span>
        </div>
        <div className="nodes">
          {steps.map(({ Icon, name, action }, i) => {
            const active = (playing || isLive) && handoff?.recipient === name;
            const done = visible.some(
              (e) =>
                e.sender === name &&
                e.kind !== "failed" &&
                e.kind !== "rejected",
            );
            const reverse =
              returning &&
              i > 0 &&
              steps.findIndex((r) => r.name === handoff?.recipient) < i &&
              i <= steps.findIndex((r) => r.name === handoff?.sender);
            return (
              <div
                className={"nodeWrap" + (active ? " active" : "")}
                key={name}
              >
                {i > 0 &&
                  (reverse ? (
                    <ArrowLeft className="returnArrow" />
                  ) : (
                    <ArrowRight />
                  ))}
                <div className="node">
                  <Icon />
                  <div>
                    <strong>{name}</strong>
                    <small>
                      {visual && name === "Scout" ? "Search frames" : action}
                    </small>
                  </div>
                  {active ? (
                    <LoaderCircle className="spin" />
                  ) : done ? (
                    <Check className="finished" />
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
        {handoff && (
          <div
            key={handoff.seq}
            className={"routeLine" + (returning ? " returning" : "")}
          >
            <strong>
              {handoff.sender}
              {handoff.sender !== handoff.recipient && (
                <> → {handoff.recipient}</>
              )}
            </strong>
            <span>{handoff.message}</span>
          </div>
        )}
      </div>
      {visual && !showEvidence && (working || playing) && (
        <div className="panel evidence scanStrip">
          <h3>
            <ScanEye />
            Scout · Visual search
          </h3>
          <p>
            {playing
              ? "Comparing the description with frames across the video"
              : stage}
          </p>
          <div className="scanTrack" />
        </div>
      )}
      {showEvidence && (
        <div className="panel evidence">
          <div className="flowTitle">
            <h3>
              <ScanEye />
              Scout’s matches
            </h3>
            <small>
              {evidence.frames.toLocaleString()} frames → {evidence.shortlist}{" "}
              scenes → {evidence.matches.length} picks ·{" "}
              {time(evidence.duration)}
            </small>
          </div>
          <div className="matches">
            {evidence.matches.map((match, i) => {
              const selected = (rank ?? preview) === i + 1 && showChoice;
              const kept =
                latestCut &&
                match.time >= latestCut.start! &&
                match.time < latestCut.end!;
              return (
                <button
                  key={match.time}
                  type="button"
                  aria-pressed={preview === i + 1 && showChoice}
                  className={selected ? "selected" : ""}
                  onClick={() => {
                    setPreview(i + 1);
                    setPosition(match.time);
                    setReplay(null);
                  }}
                >
                  <span className="still">
                    <img
                      src={match.image}
                      alt={`Match ${i + 1} at ${time(match.time)}`}
                    />
                    <b>#{i + 1}</b>
                    <span>
                      <Play />
                      {time(match.time)}
                    </span>
                  </span>
                  <span className="score">
                    <span title="Cosine similarity between the frame and your description. Higher scores indicate stronger matches.">
                      CLIP {match.score.toFixed(3)}
                    </span>
                    {kept ? (
                      <strong>In cut</strong>
                    ) : selected ? (
                      <strong>Selected</strong>
                    ) : (
                      <span>Preview</span>
                    )}
                  </span>
                </button>
              );
            })}
          </div>
          {edit?.choices && (
            <div className="cutChoices">
              <strong>
                Editor compared {edit.choices.length}{" "}
                {edit.choices.length === 1 ? "cut" : "cuts"}
              </strong>
              {edit.choices.map((c) => {
                const picked = c.start === edit.start && c.end === edit.end;
                return (
                  <button
                    key={c.start + "-" + c.end}
                    title={`Preview ${time(c.start)} – ${time(c.end)}`}
                    className={picked ? "chosenCut" : ""}
                    onClick={() => {
                      setPosition(c.start);
                      setReplay(null);
                    }}
                  >
                    {picked && <Check />}
                    {time(c.start)} – {time(c.end)}
                  </button>
                );
              })}
            </div>
          )}
          {choose && focus && (
            <div className="pickLine">
              <span>Pick a thumbnail to preview the original.</span>
              <button className="generate" onClick={() => create(preview)}>
                <Scissors />
                Create clip from {time(focus.time)}
              </button>
            </div>
          )}
        </div>
      )}
      <div className="desk">
        <div className="panel history">
          <div className="flowTitle">
            <h3>Activity</h3>
            {!working && activeEvents.length > 1 && (
              <button
                onClick={() => {
                  setPosition(null);
                  setPreview(rank ?? 1);
                  if (!playing && visual)
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  setReplay(playing ? null : 1);
                }}
              >
                <RotateCcw />
                {playing ? "Stop replay" : "Replay handoffs"}
              </button>
            )}
            {working && pin !== null && (
              <button onClick={() => select(null)}>Follow live</button>
            )}
          </div>
          {visual && anchor !== undefined && (
            <Timeline events={visible} seek={setPosition} anchor={anchor} />
          )}
          {!visual && (
            <div className="tabs">
              {candidates.map((n) => {
                const index = clips.findIndex((c) => c.candidate === n);
                return (
                  <button
                    key={n}
                    aria-pressed={n === current}
                    onClick={() => select(n)}
                  >
                    {index >= 0 ? "Clip " + (index + 1) : "Candidate " + n}
                  </button>
                );
              })}
              {fallback && (
                <button aria-pressed={!current} onClick={() => select(null)}>
                  Fallback
                </button>
              )}
            </div>
          )}
          {visible.length === 0 ? (
            <p className="waiting">{stage}</p>
          ) : (
            <div className="activityList" ref={feed}>
              {visible.map((e) => (
                <div key={e.seq} className={"entry " + e.kind}>
                  <div>
                    <strong>
                      {e.sender}
                      {e.sender !== e.recipient && <> → {e.recipient}</>}
                    </strong>
                    {e.start !== undefined && (
                      <button
                        onClick={() => setPosition(e.start!)}
                        title="Play source from here"
                      >
                        <Play />
                        {time(e.start)} – {time(e.end!)}
                      </button>
                    )}
                  </div>
                  <p>{e.message}</p>
                </div>
              ))}
            </div>
          )}
          {current && !visual && (
            <Timeline events={visible} seek={setPosition} />
          )}
        </div>
        <div className="panel monitor">
          {showClip ? (
            <>
              <video
                ref={player}
                key={clip.url}
                controls
                playsInline
                preload="metadata"
                src={
                  clip.url +
                  "#t=" +
                  (anchor === undefined
                    ? 0.1
                    : Math.max(0, anchor - clip.start))
                }
                aria-label="Selected clip"
              />
              {anchor !== undefined && (
                <button
                  className="sourceLink"
                  onClick={() => {
                    if (player.current) {
                      player.current.currentTime = 0;
                      void player.current.play();
                    }
                  }}
                >
                  <Play />
                  Play from beginning
                </button>
              )}
              <button
                className="sourceLink"
                onClick={() => setPosition(clip.start)}
              >
                {Math.round(clip.end - clip.start)}s · View original at{" "}
                {time(clip.start)}
              </button>
              <a
                className="download"
                href={clip.url}
                download={`CutPilot-${clips.indexOf(clip) + 1}.mp4`}
              >
                <Download />
                Download MP4
              </a>
            </>
          ) : (
            <>
              <h3>Original video</h3>
              {visual ? (
                focus && showEvidence ? (
                  <video
                    className="original"
                    controls
                    playsInline
                    preload="auto"
                    key={position ?? focus.time}
                    aria-label="Source preview"
                    src={`/api/media/${id}/source.mp4#t=${position ?? focus.time}`}
                  />
                ) : (
                  <p className="waiting">
                    {playing ? "Waiting for the ranked frames" : stage}
                  </p>
                )
              ) : (
                <iframe
                  title="Source preview"
                  allow="autoplay; fullscreen"
                  allowFullScreen
                  src={`https://www.youtube-nocookie.com/embed/${id}${position !== null ? "?start=" + Math.floor(position) + "&autoplay=1" : ""}`}
                />
              )}
              {clip && !playing && (
                <button
                  className="sourceLink"
                  onClick={() => {
                    setPosition(null);
                    setPreview(rank ?? 1);
                  }}
                >
                  Back to clip
                </button>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
