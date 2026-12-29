import { test, expect } from "@playwright/test";

test("create, reconnect, inspect, reject and search a real run", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New run" }).first().click();
  await page
    .getByLabel("Task", { exact: true })
    .fill("Check cart quantity multiplication");
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.locator(".timeline li").first()).toBeVisible();
  // Simulate a lost connection on the first detail read after reconnect.
  let interrupted = false;
  await page.route("**/api/v1/tasks/*", async (route) => {
    if (!interrupted && route.request().method() === "GET") {
      interrupted = true;
      return route.abort("connectionreset");
    }
    return route.continue();
  });
  await page.reload();
  await expect(page.getByText("Static review passed")).toBeVisible({
    timeout: 65000,
  });
  expect(interrupted).toBe(true);
  await expect(page.locator(".add")).toContainText("unit_price * quantity");
  await page.getByRole("button", { name: "Checks", exact: true }).click();
  await expect(page.getByText("Base snapshot · original")).toBeVisible();
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await page.getByRole("button", { name: "Reject patch", exact: true }).click();
  await expect(page.locator(".detailtitle .status")).toHaveText("Rejected");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByLabel("Search workspace").fill("multiplication");
  await expect(page.locator("dialog .result").first()).toContainText(
    "Check cart",
  );
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByLabel("Toggle sidebar").click();
  await page
    .getByRole("button", { name: "Overview", exact: true })
    .first()
    .click();
  await expect(page.locator(".hero")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});

test("select another owned fixture and confirm a simulated draft", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New run" }).first().click();
  await page
    .locator("form select")
    .selectOption({ label: "sandbox/identity-api" });
  await page.getByRole("button", { name: "Start run" }).click();
  await page.locator(".decision .primary").click({ timeout: 65000 });
  await page.locator("dialog .primary").click();
  await expect(page.locator(".detailtitle .status")).toHaveText("Simulated", {
    timeout: 25000,
  });
  await expect(
    page.getByText("No external pull request was created."),
  ).toBeVisible();
});
