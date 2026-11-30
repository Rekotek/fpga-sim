// Devices without a model on the board drawing (decision 195): drawn at their place from the board file,
// a hover names the device and its version; the list under the drawing names every device.
import { expect, test, type Page } from "@playwright/test";
import { build, createFromExample, openWithKey, sim } from "./stand";

// FPGASIM_SHOTS=<folder>: pictures of the running design on a large drawing, for a look by eye.
const shots = process.env.FPGASIM_SHOTS;

async function shoot(page: Page, name: string): Promise<void> {
  if (!shots) return;
  await page.setViewportSize({ width: 1800, height: 1150 });
  expect(await build(page)).toBe("ok");
  if ((await sim(page, (api) => api.state().run)) !== "running") await page.getByTestId("run").click();
  await page.mouse.move(1, 1);
  await page.waitForTimeout(1500);
  await page.getByTestId("board").screenshot({ path: `${shots}/${name}.png` });
}

async function hover(page: Page, point: { x: number; y: number }): Promise<string> {
  const box = await page.getByTestId("board").boundingBox();
  if (!box) throw new Error("нет области платы");
  await page.mouse.move(box.x + point.x, box.y + point.y);
  const hint = page.locator(".board-hint");
  await expect(hint).toBeVisible();
  return (await hint.textContent()) ?? "";
}

test("20K: HDMI, звук и флеш на рисунке; список под ним называет все устройства", async ({ page }) => {
  await openWithKey(page);
  await createFromExample(page, "blink3");
  const devices = await sim(page, (api) => api.devices());
  expect(devices.filter((d) => d.drawn).map((d) => d.id)).toEqual(["hdmi", "i2s", "flash"]);
  expect(devices.filter((d) => !d.drawn).map((d) => d.id)).toEqual(["ms5351", "tf", "sdram"]);
  await expect(page.getByTestId("devices-summary")).toContainText("(6)");

  const hdmi = devices.find((d) => d.id === "hdmi")?.point;
  if (!hdmi) throw new Error("нет точки HDMI");
  const text = await hover(page, hdmi);
  expect(text).toContain("HDMI");
  expect(text).toContain("появится в версии 2");
  const flash = devices.find((d) => d.id === "flash")?.point;
  if (!flash) throw new Error("нет точки флеш-памяти");
  expect(await hover(page, flash)).toContain("модели не будет");
  await shoot(page, "board-20k");
});

test("9K: HDMI и флеш на рисунке; список под ним называет все устройства", async ({ page }) => {
  await openWithKey(page);
  await createFromExample(page, "buttons_9k");
  const devices = await sim(page, (api) => api.devices());
  expect(devices.filter((d) => d.drawn).map((d) => d.id)).toEqual(["hdmi", "flash"]);
  await expect(page.getByTestId("devices-summary")).toContainText("(4)");
  await shoot(page, "board-9k");
});
