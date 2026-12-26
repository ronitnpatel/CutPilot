import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 900 },
  });
  page.on("pageerror", (err) => console.error(err));
  const snap = (name) =>
    page.screenshot({ path: ".cutpilot/" + name + ".png", fullPage: true });
  await page.goto("http://127.0.0.1:3000", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: "Visual search" }).click();
  await page
    .locator("#url")
    .fill("https://www.youtube.com/watch?v=I5nGSDF04Ts");
  await page.getByRole("button", { name: "Keyboard" }).click();
  await snap("visual-setup");
  await page.getByRole("button", { name: "Search video" }).click();
  const choices = page.locator(".matches button");
  await page
    .locator(".pickLine button, .error")
    .first()
    .waitFor({ timeout: 900000 });
  if (await page.locator(".error").count())
    throw Error(await page.locator(".error").innerText());
  assert.equal(await choices.count(), 3);
  const times = (await page.locator(".still span").allTextContents()).map((t) =>
    t.split(":").reduce((v, s) => v * 60 + Number(s), 0),
  );
  console.log("Search results", times);
  // Only use the reference to evaluate the returned matches.
  const target = 13 * 60 + 43;
  const index = times.findIndex((t) => Math.abs(t - target) <= 3);
  assert.ok(index >= 0);
  await choices.nth(index).click();
  await page.waitForFunction(
    (t) =>
      Math.abs(document.querySelector("video.original").currentTime - t) < 1,
    times[index],
  );
  await snap("visual-matches");
  await page.locator(".pickLine button").click();
  await page.locator(".entry.selected").waitFor();
  await snap("visual-handoff");
  await page
    .locator(".monitor a.download, .error")
    .first()
    .waitFor({ timeout: 900000 });
  if (await page.locator(".error").count())
    throw Error(await page.locator(".error").innerText());
  console.log(page.url());
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator(".monitor a.download").waitFor();
  await page.waitForFunction(
    () => document.querySelector("video").readyState >= 2,
  );
  await snap("visual-done");
  const result = await page.locator("video").evaluate(async (el) => {
    el.muted = true;
    await el.play();
    el.pause();
    return [el.duration, el.videoWidth, el.videoHeight];
  });
  console.log(result);
  assert.ok(result[0] >= 30 && result[0] <= 60);
  assert.deepEqual(result.slice(1), [720, 1280]);
  assert.equal(
    await page.locator(".selected .score strong").innerText(),
    "In cut",
  );
  await page.getByRole("button", { name: "Replay handoffs" }).click();
  await page.locator(".entry.selected").waitFor();
  await page.waitForTimeout(600);
  await snap("visual-replay");
  await page.getByRole("button", { name: "Stop replay" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await snap("visual-mobile");
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
} finally {
  await browser.close();
}
