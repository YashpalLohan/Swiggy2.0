import { expect, test } from "@playwright/test";

test("demo squad orders together, tracks delivery, books a table and opens Ops", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Maple Floor 4" })).toBeVisible();

  await page.getByRole("button", { name: /Demo mode · OFF/ }).click();
  await expect(page.getByText("Squad fit is ready", { exact: false })).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: /Build this squad cart/ }).first().click();
  await expect(page.getByText("The squad cart")).toBeVisible();
  await page.getByRole("button", { name: /Join Gate B pool/ }).click();
  await expect(page.getByRole("heading", { name: "Your delivery is pooling" })).toHaveCount(1);

  for (let i = 1; i <= 4; i++) {
    await page.getByRole("button", { name: "Simulate pay" }).first().click();
    await expect(page.getByRole("button", { name: new RegExp(`${i}/4 paid`) })).toBeVisible();
  }
  await page.getByRole("button", { name: /Time-lapse \+5 min/ }).click();
  await expect(page.getByText("2 squads joined · fees split across the gate drop")).toBeVisible();
  await page.getByRole("button", { name: /Time-lapse \+5 min/ }).click();
  await expect(page.getByText("3 squads joined · fees split across the gate drop")).toBeVisible();
  await page.getByRole("button", { name: "Close window" }).click();
  await page.getByRole("button", { name: /Confirm checkout/ }).click();
  await expect(page.getByRole("heading", { name: "On its way to your gate" })).toBeVisible();
  for (let i = 0; i < 4; i++) await page.getByRole("button", { name: /Time-lapse tracking/ }).click();
  await expect(page.getByRole("heading", { name: "Your squad order is here!" })).toBeVisible();

  await page.getByRole("button", { name: /Squad Table/ }).click();
  await expect(page.getByRole("heading", { name: "A table that fits the whole squad" })).toBeVisible();
  await page.getByRole("button", { name: /See available times/ }).first().click();
  await page.getByRole("button", { name: /19:00/ }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Confirm table booking" }).click();
  await expect(page.getByText("Table confirmed ✓")).toBeVisible();

  await page.getByRole("button", { name: "Ops" }).click();
  await expect(page.getByRole("heading", { name: "Northstar Ops" })).toBeVisible();
  await expect(page.getByText(/Pool engine is simulated/)).toBeVisible();
});
