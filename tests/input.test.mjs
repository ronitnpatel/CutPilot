import { test } from "node:test";
import assert from "node:assert/strict";
import { samples, sourceId, validate, youtubeId } from "../lib/input.ts";
test("only listed NASA demos use the local video path", () => {
  for (const s of samples) {
    assert.equal(sourceId(s.url), s.id);
    assert.equal(sourceId(s.url + "../other"), null);
    assert.equal(youtubeId(s.url), null);
  }
});
const id = "3PuHGKnboNY";
test("recognizes individual videos only", () => {
  for (const path of [
    "youtu.be/",
    "https://www.youtube.com/watch?v=",
    "m.youtube.com/shorts/",
    "youtube.com/embed/",
  ])
    assert.equal(youtubeId(path + id + "#t=12"), id);
  for (const path of [
    "other.com/",
    "youtu.be.evil.net/",
    "youtube.com/playlist?list=",
    "youtube.com@other.com/",
    "http://127.0.0.1/",
  ])
    assert.equal(youtubeId(path + id), null);
});
test("requires bounded instructions and clip settings", () => {
  const settings = {
    url: "youtu.be/" + id,
    prompt: "Stories",
    count: 3,
    length: "30–60 sec",
    layout: "blur",
    subtitles: true,
  };
  assert.equal(validate(settings), null);
  assert.equal(
    validate({ ...settings, workflow: "auto", url: samples[0].url }),
    null,
  );
  assert.ok(validate({ ...settings, workflow: "auto", visualRank: 1 }));
  const visual = { ...settings, workflow: "visual" };
  assert.equal(validate(visual), null);
  assert.equal(validate({ ...visual, visualRank: 3 }), null);
  for (const visualRank of [0, 1.2, "1", 4, null])
    assert.ok(validate({ ...visual, visualRank }));
  assert.ok(validate({ ...settings, visualRank: 1 }));
  for (const bad of [
    { count: 6 },
    { count: 0 },
    { count: 2.5 },
    { prompt: " " },
    { length: "constructor" },
    { layout: "other" },
    { subtitles: "false" },
  ])
    assert.ok(validate({ ...settings, ...bad }));
});
