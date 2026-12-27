export const lengths = {
  "30–60 sec": [30, 60],
  "30–40 sec": [30, 40],
  "40–50 sec": [40, 50],
  "50–60 sec": [50, 60],
} as const;
export type Settings = {
  workflow?: "auto" | "agents" | "classic" | "visual";
  visualRank?: number;
  url: string;
  prompt: string;
  count: number;
  length: keyof typeof lengths;
  layout: "blur" | "crop";
  subtitles: boolean;
};
export type Clip = {
  start: number;
  end: number;
  title: string;
  url: string;
  candidate?: number | null;
};
export function youtubeId(value: string) {
  try {
    const raw = value.trim();
    const url = new URL(/^https?:\/\//i.test(raw) ? raw : "https://" + raw);
    if (url.username || url.password || url.port) return null;
    const host = url.hostname.replace(/^www\./, "");
    const path = url.pathname.replace(/\/$/, "");
    let id: string | null = null;
    if (host === "youtu.be") id = path.slice(1);
    if (
      [
        "youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
      ].includes(host)
    ) {
      id =
        path === "/watch"
          ? url.searchParams.get("v")
          : (path.match(/^\/(?:embed|shorts|live)\/([^/]+)$/)?.[1] ?? null);
    }
    return id && /^[\w-]{11}$/.test(id) ? id : null;
  } catch {
    return null;
  }
}
export const samples = [
  {
    id: "nasa.bennu",
    name: "Bennu",
    url: "https://svs.gsfc.nasa.gov/12713/",
    prompt:
      "Find where she explains how big the asteroid is with a visual example.",
  },
  {
    id: "nasa.hubble",
    name: "Hubble",
    url: "https://svs.gsfc.nasa.gov/12299/",
    prompt: "Find where she explains how gravity works using an animation.",
  },
] as const;
export function sourceId(url: string) {
  return (
    samples.find((sample) => sample.url === url.trim())?.id ?? youtubeId(url)
  );
}
export function sourceVideo(id: string) {
  return `/api/media/${id}/source.${id.startsWith("nasa.") ? "webm" : "mp4"}`;
}
export function validate(input: Settings) {
  if (
    !input ||
    typeof input.url !== "string" ||
    input.url.length > 2048 ||
    !sourceId(input.url)
  )
    return "Enter a valid YouTube video link.";
  if (
    typeof input.prompt !== "string" ||
    !input.prompt.trim() ||
    input.prompt.length > 600
  )
    return "Describe the moments you want in 1–600 characters.";
  if (
    (input.workflow !== undefined &&
      !["auto", "agents", "classic", "visual"].includes(input.workflow)) ||
    (input.visualRank !== undefined &&
      (input.workflow !== "visual" ||
        !Number.isInteger(input.visualRank) ||
        input.visualRank < 1 ||
        input.visualRank > 3)) ||
    !Number.isInteger(input.count) ||
    input.count < 1 ||
    input.count > 5 ||
    typeof input.length !== "string" ||
    !Object.hasOwn(lengths, input.length) ||
    !["blur", "crop"].includes(input.layout) ||
    typeof input.subtitles !== "boolean"
  )
    return "Check your clip settings.";
  return null;
}
