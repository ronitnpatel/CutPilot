import { spawn } from "node:child_process";
import path from "node:path";
import {
  lengths,
  validate,
  youtubeId,
  type Settings,
} from "../../../lib/input";

export const runtime = "nodejs";

let active = false;

export async function POST(request: Request) {
  if (
    !request.headers.get("content-type")?.startsWith("application/json") ||
    Number(request.headers.get("content-length")) > 10000
  )
    return new Response(null, { status: 415 });
  const settings: Settings = await request.json().catch(() => null);
  const problem = validate(settings);
  if (problem) return Response.json({ error: problem }, { status: 400 });
  if (active) return new Response(null, { status: 409 });

  const { prompt, count, length, layout, subtitles } = settings;
  const job = {
    workflow: settings.workflow ?? "classic",
    id: youtubeId(settings.url),
    prompt: prompt.trim(),
    count: settings.workflow === "visual" ? 1 : count,
    visualRank: settings.visualRank,
    bounds: lengths[length],
    layout,
    subtitles,
  };
  const python = path.resolve(
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
  const child = spawn(python, ["-u", "-m", "pipeline.main"], {
    windowsHide: true,
    timeout: 10800000,
    env: { ...process.env, PYTHONUTF8: "1" },
  });
  active = true;
  let cancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      child.stdout.on("data", (chunk: Buffer) => {
        if (!cancelled) controller.enqueue(chunk);
      });
      child.stderr.on("data", (chunk: Buffer) =>
        console.error(chunk.toString()),
      );
      child.on("error", (err) => console.error(err.message));
      child.stdin.on("error", (err) => console.error(err.message));
      child.on("close", (code) => {
        active = false;
        if (!cancelled) {
          if (code !== 0)
            controller.enqueue(
              new TextEncoder().encode(
                JSON.stringify({
                  error:
                    "The processing worker stopped. Check the Python setup and try again.",
                }) + "\n",
              ),
            );
          controller.close();
        }
      });
      child.stdin.end(JSON.stringify(job));
    },
    cancel() {
      cancelled = true;
      child.kill();
    },
  });
  return new Response(stream, {
    headers: {
      "Content-Type": "application/x-ndjson",
      "Cache-Control": "no-store, no-transform",
    },
  });
}
