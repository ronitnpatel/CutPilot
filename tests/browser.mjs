import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const [url, prompt] = process.argv.slice(2);
assert.ok(url && prompt, "Pass a YouTube URL and a prompt in quotes");
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage();
  await page.goto("http://127.0.0.1:3000", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Generate clips" }).click();
  await page.locator("form").getByRole("alert").waitFor();
  await page.locator("#url").fill(url);
  await page.locator("#prompt").fill(prompt);
  await page.getByRole("button", { name: "Generate clips" }).click();
  await page
    .locator("section .resultTop button,.error")
    .first()
    .waitFor({ timeout: 10800000 });
  if (await page.locator(".error").count())
    throw Error(await page.locator(".error").innerText());
  const tabs = await page
    .locator(".tabs button")
    .filter({ hasText: /^Clip / })
    .all();
  const count = tabs.length || (await page.locator(".clips video").count());
  assert.ok(count > 0 && count <= 3);
  for (let i = 0; i < count; i++) {
    if (tabs.length) await tabs[i].click();
    const container = tabs.length
      ? page.locator(".monitor")
      : page.locator(".clips article").nth(i);
    const video = container.locator("video");
    const result = await video.evaluate(async (el) => {
      el.muted = true;
      await el.play();
      el.currentTime = 5;
      await new Promise((resolve) =>
        el.addEventListener("seeked", resolve, { once: true }),
      );
      el.pause();
      return {
        seconds: el.duration,
        size: [el.videoWidth, el.videoHeight],
        position: el.currentTime,
      };
    });
    assert.deepEqual(result.size, [720, 1280]);
    assert.ok(
      result.seconds >= 30 && result.seconds <= 60 && result.position >= 5,
    );
    const pending = page.waitForEvent("download");
    await container.locator("a.download").click();
    const file = await pending;
    assert.equal(await file.failure(), null);
    console.log(file.suggestedFilename(), result);
  }
} finally {
  await browser.close();
}
