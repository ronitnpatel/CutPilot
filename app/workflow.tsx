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
  GitFork,
} from "lucide-react";
import { sourceVideo, type Clip } from "../lib/input";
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
  moment?: Moment;
  modality?: string;
  tool?: ToolTrace;
  unavailable?: boolean;
  options?: Record<string, string>;
  decision?: string;
};

type Hit = {
  modality: string;
  start: number;
  end: number;
  score: number;
  description: string;
  source: string;
  image?: string;
};
type Moment = {
  score: number;
  gap: number;
  ranks: number[];
  evidence: Hit[];
  support?: Hit;
};
export type Retrieval = {
  routes: { modality: string; query: string; optional?: boolean }[];
  expansion?: { topic: string; related: string; visual: string };
  skipped?: string[];
  declined?: string[];
  workers?: number;
  guidedFrames?: number;
  groups: Record<string, Hit[]>;
  tolerance: number;
  frames?: number;
  matches?: number;
  best?: Moment;
};

type ToolTrace = {
  id: number;
  origin: string;
  name: string;
  argument: string;
  startedMs: number;
  endedMs?: number;
  output?: string;
};

function elapsed(ms: number) {
  return ms >= 1000 ? (ms / 1000).toFixed(2) + "s" : Math.round(ms) + " ms";
}

const toolLabels: Record<string, string> = {
  search_transcript: "Search spoken words",
  expand_transcript: "Search related phrases",
  search_visual_frames: "Search video frames",
  analyze_audio: "Check audio levels",
  retrieve_dialogue: "Read nearby dialogue",
};

const signalLabels: Record<string, string> = {
  transcript: "Spoken words",
  visual: "Video frames",
  audio: "Audio levels",
};

const scoutChoices: Record<string, string> = {
  "1": "Search related phrases and skip optional audio",
  "2": "Check audio levels",
  "3": "Search related phrases and check audio levels",
  "4": "Continue with the required searches",
};

function ToolActivity({
  visible,
  workers,
}: {
  visible: Activity[];
  workers: number;
}) {
  const calls = new Map<number, Activity & { tool: ToolTrace }>();
  for (const event of visible) {
    if (event.tool) calls.set(event.tool.id, { ...event, tool: event.tool });
  }
  if (!calls.size) return null;
  const plan = visible.find((e) => e.kind === "tool_plan");
  const rows = Array.from(calls.values());
  const running = rows.filter((e) => e.tool.endedMs === undefined).length;
  // Remove idle gaps (e.g. model planning) from the chart only. With at most
  // two active workers, the excess of summed intervals over their union is overlap.
  let end = 0,
    busy = 0,
    overlap = 0;
  const pairs = new Set<string>();
  rows.forEach(({ tool }, i) => {
    for (const { tool: earlier } of rows.slice(0, i)) {
      if ((earlier.endedMs ?? Infinity) > tool.startedMs) {
        pairs.add(
          [earlier.name, tool.name]
            .map((name) => toolLabels[name] ?? name)
            .join(" + "),
        );
      }
    }
  });
  const shared: { left: number; width: number }[] = [];
  const bars = rows.map(({ tool }) => {
    const start = tool.startedMs;
    const stop = tool.endedMs ?? start;
    const left = busy - Math.max(0, end - start);
    const width = stop - start;
    const common = Math.max(0, Math.min(end, stop) - start);
    if (common) shared.push({ left, width: common });
    overlap += common;
    busy += Math.max(0, stop - Math.max(start, end));
    end = Math.max(end, stop);
    return { left, width };
  });
  return (
    <div className="toolActivity">
      <div className="flowTitle">
        <h3>
          <GitFork />
          How Scout searched
        </h3>
        <small>
          {running > 1
            ? "Running in parallel"
            : overlap > 0
              ? elapsed(overlap) + " in parallel"
              : workers === 1
                ? "Sequential mode"
                : running
                  ? "Running"
                  : "No overlap"}
          {" · "}
          {workers} worker{workers !== 1 && "s"} max
        </small>
      </div>
      {(running > 1 || overlap > 0) && (
        <p className="parallelFinding">
          <strong>
            {running > 1
              ? "Two searches running together"
              : "Searches ran together"}
          </strong>
          {pairs.size > 0 && <span>{Array.from(pairs).join(" · ")}</span>}
        </p>
      )}
      {plan?.options && (
        <details className="toolPlan">
          <summary>
            Scout chose to{" "}
            {scoutChoices[plan.decision ?? ""]?.toLowerCase() ??
              "run a follow-up search"}
          </summary>
          {Object.entries(plan.options).map(([id, text]) => (
            <p key={id}>
              {id === plan.decision ? "✓ " : ""}
              {scoutChoices[id] ?? text}
            </p>
          ))}
          <p>{plan.message}</p>
        </details>
      )}
      {rows.map(({ tool, kind }, i) => (
        <details key={tool.id} className={"toolRow " + kind}>
          <summary>
            <b>{toolLabels[tool.name] ?? tool.name}</b>
            <small>{tool.origin}</small>
            <span className="toolBar" aria-hidden="true">
              {tool.endedMs !== undefined && busy > 0 && (
                <i
                  style={{
                    left: (bars[i].left * 100) / busy + "%",
                    width: (bars[i].width * 100) / busy + "%",
                  }}
                />
              )}
              {shared.map((segment) => {
                const start = Math.max(segment.left, bars[i].left);
                const end = Math.min(
                  segment.left + segment.width,
                  bars[i].left + bars[i].width,
                );
                return (
                  end > start && (
                    <em
                      key={segment.left}
                      style={{
                        left: (start * 100) / busy + "%",
                        width: ((end - start) * 100) / busy + "%",
                      }}
                    />
                  )
                );
              })}
            </span>
            <span className="toolDuration">
              {tool.endedMs === undefined ? "Running" : elapsed(bars[i].width)}
            </span>
            <small className="toolOutput">
              {tool.output ?? "Awaiting result"}
            </small>
          </summary>
          <p>
            <strong>Tool</strong> · <code>{tool.name}</code>
          </p>
          <p>
            <strong>Input</strong> · {tool.argument}
          </p>
          {tool.output && (
            <p>
              <strong>Output</strong> · {tool.output}
            </p>
          )}
          <p>
            Started at {tool.startedMs.toFixed(2)} ms
            {tool.endedMs !== undefined &&
              " · Finished at " + tool.endedMs.toFixed(2) + " ms"}{" "}
            from the start of Auto
          </p>
        </details>
      ))}
      <small>
        Striped sections mark overlapping searches. Idle gaps are omitted.
        Expand a row for tool inputs, results and exact timings.
      </small>
    </div>
  );
}

function precise(seconds: number) {
  const ticks = Math.round(seconds * 10);
  return time(ticks / 10) + "." + (ticks % 10);
}

function EvidenceAlignment({
  moment,
  seek,
}: {
  moment: Moment;
  seek: (s: number) => void;
}) {
  const hits = [
    ...moment.evidence,
    ...(moment.support ? [moment.support] : []),
  ];
  const start = Math.max(0, Math.min(...hits.map((h) => h.start)) - 1);
  const end = Math.max(...hits.map((h) => h.end)) + 1;
  const position = (s: number) => ((s - start) / (end - start)) * 100 + "%";
  return (
    <div className="alignment">
      <strong>How the evidence lines up</strong>
      <small>
        Source video · {precise(start)}–{precise(end)}
      </small>
      {hits.map((hit) => (
        <button
          key={hit.modality}
          className={"alignmentRow " + hit.modality}
          onClick={() => seek(hit.start)}
        >
          <span>{signalLabels[hit.modality]}</span>
          <span className="alignmentTrack" aria-hidden="true">
            <i
              style={{
                left: position(hit.start),
                width: position(start + hit.end - hit.start),
              }}
            />
          </span>
          <span>
            {precise(hit.start)}
            {hit.start !== hit.end && "–" + precise(hit.end)}
          </span>
        </button>
      ))}
    </div>
  );
}

function SearchEvidence({
  data,
  visible,
  seek,
}: {
  data: Retrieval;
  visible: Activity[];
  seek: (s: number) => void;
}) {
  const ranked = visible.some((e) => e.kind === "ranked");
  const chosen = visible.find((e) => e.moment)?.moment;
  const moment = chosen ?? (ranked ? data.best : undefined);
  const required = data.routes.filter((r) => !r.optional);
  const combined = required.length > 1;
  const expansion = visible.some((e) => e.kind === "expanded")
    ? data.expansion
    : undefined;
  return (
    <div className="panel evidence autoEvidence">
      <div className="flowTitle">
        <h3>
          <Search />
          {chosen ? "Selected evidence" : "Scout’s evidence"}
        </h3>
        <small>
          {required.map((r) => r.modality).join(" + ")}
          {data.routes.some((r) => r.optional) && " · optional audio"}
          {combined && " · " + data.tolerance + "s tolerance"}
        </small>
      </div>
      <div className="signals">
        {data.routes.map(({ modality, query, optional }, i) => {
          const ready = visible.some((e) => e.modality === modality);
          const skipped = ready && data.skipped?.includes(modality);
          const failed = visible.some(
            (e) => e.modality === modality && e.unavailable,
          );
          const hits = ready ? data.groups[modality] : undefined;
          const rank = moment?.ranks[i] ?? 1;
          const hit = optional ? moment?.support : hits?.[rank - 1];
          return (
            <div className="signal" key={modality}>
              <strong>
                {modality}
                {failed ? (
                  <small>Unavailable</small>
                ) : skipped ? (
                  <small>Skipped</small>
                ) : optional ? (
                  <small>Supporting</small>
                ) : (
                  hits && (
                    <small>
                      {hits.length
                        ? "#" + rank + " of " + hits.length
                        : "No match"}
                    </small>
                  )
                )}
              </strong>
              <small>{query}</small>
              {expansion && modality === "transcript" && (
                <small className="expandedQuery">
                  Suggested terms · {expansion.related}
                </small>
              )}
              {expansion && modality === "visual" && (
                <small className="expandedQuery">
                  Suggested visual · {expansion.visual}
                </small>
              )}
              {hit ? (
                <button onClick={() => seek(hit.start)} title="Preview source">
                  {hit.image ? (
                    <img src={hit.image} alt={hit.description} />
                  ) : (
                    <span>{hit.description}</span>
                  )}
                  <b>
                    <Play />
                    {precise(hit.start)}
                    {hit.end > hit.start && " – " + precise(hit.end)}
                    <small>
                      {modality === "audio"
                        ? "+" + hit.score.toFixed(1) + " dB"
                        : (hit.image ? "CLIP " : "MiniLM ") +
                          hit.score.toFixed(3)}
                    </small>
                  </b>
                </button>
              ) : (
                <p>
                  {failed
                    ? "Search failed. See tool details."
                    : skipped
                      ? data.declined?.includes(modality)
                        ? "Scout skipped optional audio."
                        : "Skipped because required evidence was missing"
                      : optional
                        ? !ranked
                          ? "Awaiting alignment"
                          : moment
                            ? "No rise inside this moment. Audio was optional."
                            : "No aligned moment"
                        : ready
                          ? "No strong evidence"
                          : "Awaiting results"}
                </p>
              )}
              {modality === "audio" && (
                <small>Energy change only. Sound type unverified.</small>
              )}
              {modality === "visual" && ready && !skipped && !failed && (
                <small>
                  {data.guidedFrames !== undefined
                    ? data.guidedFrames +
                      " of " +
                      data.frames +
                      " frames near dialogue"
                    : data.frames + " frames searched"}
                </small>
              )}
            </div>
          );
        })}
      </div>
      {combined && ranked && (
        <div className="fusion">
          {moment ? (
            <>
              <EvidenceAlignment moment={moment} seek={seek} />
              <p>
                <strong>All {required.length} required signals matched.</strong>{" "}
                {moment.gap === 0
                  ? "They share a moment in the source."
                  : `They are ${moment.gap.toFixed(2)}s apart, within the ${data.tolerance}s limit.`}
                {moment.support && " A rise in volume adds support."}
              </p>
              <details>
                <summary>How this match was ranked</summary>
                <p>
                  Combined score {moment.score.toFixed(3)} · 75% search rank and
                  25% timing proximity
                  {moment.support && ", with an optional audio bonus"}.
                </p>
              </details>
            </>
          ) : (
            "No complete match. Showing the strongest available evidence separately."
          )}
        </div>
      )}
    </div>
  );
}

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
                : versions.slice(0, i).some((v) => v.sender === "Editor")
                  ? "Revision " +
                    versions.slice(0, i).filter((v) => v.sender === "Editor")
                      .length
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
  retrieval,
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
  retrieval?: Retrieval;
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
  const activeEvents = events.filter(
    (e) => e.candidate === current || (retrieval && e.candidate === null),
  );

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
  const anchor = rank
    ? evidence?.matches[rank - 1]?.time
    : visible
        .find((e) => e.moment)
        ?.moment?.evidence.find((h) => h.modality === "visual")?.start;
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
  function toggleReplay() {
    setPosition(null);
    setPreview(rank ?? 1);
    if (!playing && (visual || retrieval))
      document
        .querySelector(".studio .flow")
        ?.scrollIntoView({ behavior: "smooth" });
    setReplay(playing ? null : 1);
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
            {retrieval ? "How CutPilot handled your request" : "Orchestrator"}
          </h3>
          <span role="status">
            {working && <LoaderCircle className="spin" />}
            {playing
              ? "Replaying handoffs"
              : working
                ? stage
                : visual && !rank && evidence
                  ? "Choose a match"
                  : clips.length
                    ? clips.length + " ready"
                    : retrieval?.matches === 0
                      ? "No match"
                      : "Run ended"}
          </span>
          {retrieval && !working && activeEvents.length > 1 && (
            <button className="flowReplay" onClick={toggleReplay}>
              <RotateCcw />
              {playing ? "Stop replay" : "Replay workflow"}
            </button>
          )}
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
        {retrieval?.workers && (
          <ToolActivity visible={visible} workers={retrieval.workers} />
        )}
      </div>
      {retrieval && visible.some((e) => e.kind === "route") && (
        <SearchEvidence data={retrieval} visible={visible} seek={setPosition} />
      )}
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
            {!retrieval && !working && activeEvents.length > 1 && (
              <button onClick={toggleReplay}>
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
            <Timeline events={visible} seek={setPosition} anchor={anchor} />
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
              {retrieval || (id.startsWith("nasa.") && !visual) ? (
                <video
                  className="original"
                  controls
                  playsInline
                  preload="metadata"
                  key={position ?? current}
                  aria-label="Source preview"
                  src={
                    sourceVideo(id) +
                    "#t=" +
                    (position ?? anchor ?? latestCut?.start ?? 0.1)
                  }
                />
              ) : visual ? (
                focus && showEvidence ? (
                  <video
                    className="original"
                    controls
                    playsInline
                    preload="auto"
                    key={position ?? focus.time}
                    aria-label="Source preview"
                    src={sourceVideo(id) + "#t=" + (position ?? focus.time)}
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
