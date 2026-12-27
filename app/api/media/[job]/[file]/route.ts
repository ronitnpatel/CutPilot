import { createReadStream } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { Readable } from "node:stream";
import path from "node:path";
import { samples } from "../../../../../lib/input";

export const runtime = "nodejs";

export async function GET(
  request: Request,
  context: { params: Promise<{ job: string; file: string }> },
) {
  const { job, file } = await context.params;
  const source = /^[a-zA-Z0-9_-]{11}$/.test(job) && file === "source.mp4";
  const sample = samples.find((s) => s.id === job && file === "source.webm");
  if (
    !source &&
    !sample &&
    (!/^[0-9a-f]{32}$/.test(job) ||
      (file !== "workflow.json" && !/^[1-5]\.mp4$/.test(file)))
  )
    return new Response(null, { status: 404 });
  const video = path.join(
    process.cwd(),
    ".cutpilot",
    sample ? "evaluation" : source ? "cache" : "jobs",
    sample ? sample.id.slice(5) : job,
    file,
  );
  const info = await stat(video).catch(() => null);
  if (!info?.isFile()) return new Response(null, { status: 404 });
  if (file === "workflow.json")
    return new Response(await readFile(video, "utf8"), {
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "private, no-store",
      },
    });
  const { size } = info;
  const headers = new Headers({
    "Content-Type": sample ? "video/webm" : "video/mp4",
    "Accept-Ranges": "bytes",
    "Cache-Control": "private, no-store",
  });
  let start = 0,
    end = size - 1;
  const range = request.headers.get("Range");
  if (range) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(range);
    if (match?.[1]) {
      start = Number(match[1]);
      if (match[2]) end = Math.min(end, Number(match[2]));
    } else if (match?.[2]) {
      start = Math.max(0, size - Number(match[2]));
    } else start = size;
    if (start > end)
      return new Response(null, {
        status: 416,
        headers: { "Content-Range": `bytes */${size}` },
      });
    headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
  }
  headers.set("Content-Length", String(end - start + 1));
  const stream = Readable.toWeb(createReadStream(video, { start, end }));
  return new Response(stream as ReadableStream, {
    headers,
    status: range ? 206 : 200,
  });
}
