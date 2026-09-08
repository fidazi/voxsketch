import { test, expect } from "@playwright/test";

test("record, review, confirm, generate and reload an initial composite", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/");
  await page.getByRole("button", { name: "Create new session" }).click();
  await expect(page).toHaveURL(/\/sessions\/.+\/voice$/);
  await page.getByRole("button", { name: "Start Recording" }).click();
  await expect(page.getByRole("button", { name: "Stop Recording" })).toBeVisible();
  await expect(page.locator(".recording-status")).toContainText("0:01", { timeout: 10000 });
  await page.getByRole("button", { name: "Stop Recording" }).click();
  await expect(page.locator("audio").first()).toHaveAttribute("src", /^blob:/);
  await page.locator("audio").first().evaluate((audio: HTMLAudioElement) => audio.play());
  await page.getByRole("button", { name: "Submit Recording" }).click();
  await expect(page).toHaveURL(/\/transcript$/);
  await page.getByLabel("Witness description").fill("A young man with an oval face, short black hair, brown eyes, thick eyebrows, a broad nose and thin lips.");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status")).toContainText("Transcript saved.");
  await page.getByRole("button", { name: "Confirm transcript" }).click();
  await expect(page).toHaveURL(/\/attributes$/);
  await expect(page.locator('[id="hair.color"]')).toHaveValue("black");
  await expect(page.locator('[id="skin_tone"]')).toHaveValue("");
  await page.locator('[id="nose.width"]').selectOption("narrow");
  await page.getByRole("button", { name: "Save attributes" }).click();
  await expect(page.getByRole("status")).toContainText("Attributes saved.");
  await page.getByRole("button", { name: "Confirm attributes" }).click();
  await expect(page).toHaveURL(/\/result$/);
  await page.getByRole("button", { name: "Generate Initial Face" }).click();
  await expect(page.getByAltText("Initial facial composite result")).toBeVisible();
  await expect(page.getByText("Mock mode:", { exact: false })).toBeVisible();
  await expect(page.locator(".attribute-summary")).toContainText("narrow");
  await expect(page.getByAltText("Initial facial composite result")).toHaveJSProperty("naturalWidth", 512);
  await page.reload();
  await expect(page.getByText(/VERSION 1/)).toBeVisible();
  await expect(page.getByAltText("Initial facial composite result")).toHaveJSProperty("naturalWidth", 512);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  expect(errors).toEqual([]);
});

test("microphone denial is actionable", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("Permission denied", "NotAllowedError"); };
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Create new session" }).click();
  await page.getByRole("button", { name: "Start Recording" }).click();
  await expect(page.getByRole("alert")).toContainText("Microphone permission denied");
  await expect(page.getByRole("button", { name: "Start Recording" })).toBeEnabled();
});
