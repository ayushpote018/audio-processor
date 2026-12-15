import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(30000);
  page.on("pageerror", (err) => console.log("error", err));
  page.on("response", (r) => {
    if (!r.ok()) console.log(r.status(), r.url());
  });
  const url = "http://127.0.0.1:5557/";
  await page.goto(url);
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Switch to light mode");
  await page.reload();
  await page.getByTitle("Switch to dark mode").waitFor();
  await page.screenshot({ path: "upload.png" });
  await page.locator("#file").setInputFiles("tone.wav");
  await click("Open studio");
  await click("Play");
  await page.waitForTimeout(400);
  await click("Pause");
  const wave = page.getByRole("slider", { name: "Seek in waveform" }).first();
  assert(Number(await wave.getAttribute("aria-valuenow")) > 0);
  await wave.click();
  await page.waitForTimeout(100);
  assert(Math.abs(Number(await wave.getAttribute("aria-valuenow")) - 4) < 0.2);
  assert.equal(
    await page.locator(".notes [aria-pressed=true]").textContent(),
    "A",
  );
  await page.getByTitle("Correct song Sa").click();
  await page.getByTitle("Mute vocals").click();
  await click("Undo");
  await click("Redo");
  await click("Listen to original");
  await click("Return to mix");
  await page.getByLabel("Song Sa").selectOption("0");
  assert.equal(await page.locator(".notes button").count(), 36);
  assert.equal(await page.getByLabel("Semitones").count(), 0);
  for (const octave of ["Lower", "Upper", "Middle"]) {
    await click(octave + " C");
    assert.equal(
      await page
        .locator(".notes [aria-pressed=true]")
        .getAttribute("aria-label"),
      octave + " C",
    );
  }
  await click("Middle C♯");
  await page.getByLabel("Speed").press("ArrowLeft");
  await click("Save mix");
  const [pending] = await Promise.all([
    page.waitForEvent("download"),
    click("Download anyway"),
  ]);
  assert.equal(pending.suggestedFilename(), "processed_tone.wav");
  await pending.saveAs("pending.wav");
  await click("Revert to last applied");
  assert.equal(await page.getByLabel("Speed").inputValue(), "1");
  await click("Cut audio");
  const waitForAudio = async () =>
    page.getByRole("status").waitFor({ state: "hidden" });
  const seek = async (fraction, index = 0) => {
    const w = page.locator(".wave").nth(index);
    const box = await w.boundingBox();
    await w.click({ position: { x: box.width * fraction, y: 30 } });
  };
  const checkLength = async (n) => {
    await waitForAudio();
    const len = Number(await wave.getAttribute("aria-valuemax"));
    assert(Math.abs(len - n) < 0.04, "Unexpected duration " + len);
  };
  await seek(0.25);
  await page.keyboard.press("c");
  assert.equal(await page.locator(".split").count(), 2);
  await seek(0.1);
  assert.equal(await page.locator(".highlight").count(), 2);
  await click("Delete");
  await checkLength(6);
  await seek(2 / 3);
  await page.keyboard.press("c");
  await seek(0.9);
  await page.keyboard.press("Delete");
  await checkLength(4);
  await click("Undo");
  await checkLength(6);
  await click("Redo");
  await checkLength(4);
  await seek(0.25, 1);
  await page.keyboard.press("Shift+c");
  await seek(0.5, 1);
  await page.keyboard.press("Shift+c");
  await seek(0.4, 1);
  assert.equal(await page.locator(".highlight").count(), 1);
  await page.screenshot({ path: "selected.png", fullPage: true });
  await click("Delete");
  await checkLength(4);
  const [stem] = await Promise.all([
    page.waitForEvent("download"),
    page.getByTitle("Download instrumental").click(),
  ]);
  assert.equal(stem.suggestedFilename(), "processed_tone_instrumental.wav");
  await stem.saveAs("stem.wav");
  await click("Restore original splits");
  await waitForAudio();
  assert.equal(await wave.getAttribute("aria-valuemax"), "8");
  assert.equal(
    await page.getByTitle("Mute vocals").getAttribute("aria-pressed"),
    "true",
  );
  await click("Undo");
  await waitForAudio();
  await checkLength(4);
  await click("Middle A♯");
  await page.getByLabel("Speed").press("ArrowLeft");
  await click("Save mix");
  await page
    .getByRole("dialog")
    .getByText("Apply changes", { exact: true })
    .click();
  await page.getByRole("button", { name: "Applied" }).waitFor();
  assert.equal(await page.getByLabel("Format").locator("option").count(), 2);
  await click("Switch to dark mode");
  await click("Switch to light mode");
  await page.screenshot({ path: "studio.png" });
  await page.setViewportSize({ width: 375, height: 812 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  assert.equal((await page.locator("header").boundingBox()).y, 0);
  await page.waitForTimeout(300);
  assert((await page.getByLabel("Format").boundingBox()).width > 140);
  await page.screenshot({ path: "mobile.png" });
  for (const ext of ["wav", "mp3"]) {
    await page.getByLabel("Format").selectOption(ext);
    const [dl] = await Promise.all([
      page.waitForEvent("download"),
      click("Save mix"),
    ]);
    await dl.saveAs("mix." + ext);
    console.log("Saved", ext);
  }
} finally {
  await browser.close();
}
