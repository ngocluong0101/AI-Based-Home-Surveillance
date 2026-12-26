import { expect, test } from "@playwright/test";

test("navigation and content fit narrow and wide screens", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/dashboard");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const name of ["Dashboard", "Wall", "Monitoring", "Events", "Cameras", "Settings"]) {
    await page.setViewportSize({ width: 360, height: 800 });
    await nav.getByRole("link", { name: new RegExp("^" + name) }).click();
    await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
    await expect(page.locator(".page .skeleton")).toHaveCount(0);
    for (const width of [360, 390, 430, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 800 });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      expect(overflow, name + " at " + width).toBe(0);
    }
  }
});

test("mobile camera form and event review support keyboard return", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/#/cameras");
  const edit = page.getByRole("button", { name: "Edit Living room" });
  await edit.click();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  expect(await drawer.locator(".drawer-body").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await page.keyboard.press("Escape");
  await expect(edit).toBeFocused();
  await page.goto("/#/events");
  await page.getByRole("button", { name: "Table" }).click();
  const review = page.getByRole("button", { name: /^Review / }).first();
  await review.press("Enter");
  await expect(drawer).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(review).toBeFocused();
});

test("mobile filters retain their count and clear the VLM selection", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/#/events");
  const toggle = page.getByRole("button", { name: /^Filters/ });
  const verification = page.getByLabel("VLM check");
  await expect(verification).toBeHidden();
  await toggle.click();
  await verification.selectOption("confirmed");
  await toggle.click();
  await expect(toggle).toContainText("Filters (1)");
  await toggle.click();
  await page.locator("#event-filters").getByRole("button", { name: "Clear filters" }).click();
  await expect(verification).toHaveValue("all");
  await expect(toggle).not.toContainText("(1)");
});

test("a deep link reveals the selected camera in the mobile strip", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/#/monitoring/3");
  const selected = page.getByRole("navigation", { name: "Cameras" }).getByRole("button", { name: /Living room/ });
  await expect(selected).toHaveAttribute("aria-current", "true");
  for (const width of [360, 1280, 390]) {
    await page.setViewportSize({ width, height: 740 });
    await expect(selected).toBeInViewport({ ratio: 0.95 });
  }
});
