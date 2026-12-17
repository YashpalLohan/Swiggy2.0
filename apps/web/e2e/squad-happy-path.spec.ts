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
