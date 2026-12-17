import { expect, test } from "@playwright/test";

test("demo squad orders together, tracks delivery, books a table and opens Ops", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Maple Floor 4" })).toBeVisible();

  await page.getByRole("button", { name: /Demo mode · OFF/ }).click();
  await expect(page.getByText("Complete: pooled food delivery", { exact: false })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Northstar Ops" })).toBeVisible();
  await expect(page.getByRole("dialog", { name: "Behind the scenes MCP calls" })).toBeVisible();
  await expect(page.getByText("mock.search_restaurants").first()).toBeVisible();
  await expect(page.getByText("mock.book_table")).toBeVisible();
  await expect(page.getByText("The 48 discovered live tool schemas are not called.", { exact: false })).toBeVisible();
  await expect(page.getByText(/Pool engine is simulated/)).toBeVisible();
});

test("impact simulator exports a scenario and research insights load sample data locally", async ({ page }) => {
  await page.goto("/impact");
  await expect(page.getByRole("heading", { name: "Campus impact simulator" })).toBeVisible();
  await expect(page.getByText("Illustrative model. Replace assumptions with campus survey data.")).toBeVisible();
  await page.getByRole("button", { name: "Conservative preset" }).click();
  const csvDownload=page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await csvDownload).suggestedFilename()).toBe("swiggy-squad-impact.csv");
  const pngDownload=page.waitForEvent("download");
  await page.getByRole("button", { name: "Export summary PNG" }).click();
  expect((await pngDownload).suggestedFilename()).toBe("swiggy-squad-impact.png");

  await page.goto("/research");
  await expect(page.getByRole("heading", { name: "Research insights" })).toBeVisible();
  await page.getByRole("button", { name: "Load sample data" }).click();
  await expect(page.getByText(/SAMPLE DATA/)).toBeVisible();
  await expect(page.getByText("Group vs solo ordering share")).toBeVisible();
  await expect(page.getByText("Willingness to pool by wait time")).toBeVisible();
  await expect(page.getByText("Top 3 pain points")).toBeVisible();
  await page.getByRole("textbox", { name: "Key insight · editable" }).fill("Local survey insight persisted.");
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Key insight · editable" })).toHaveValue("Local survey insight persisted.");
});
