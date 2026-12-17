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
  await expect(page.getByText(/checkout confirmed/)).toBeVisible();
  await expect(page.getByText(/order delivered/)).toBeVisible();

  await page.goto("/rider");
  await expect(page.getByRole("heading", { name: "Rider handover" })).toBeVisible();
  await expect(page.getByText("3 squad orders")).toBeVisible();
  await expect(page.getByLabel("Handover code").first()).toBeVisible();
  await page.getByRole("checkbox", { name: "Handed over" }).first().check();
  await page.getByLabel("Switch role view").selectOption("restaurant");
  await expect(page.getByRole("heading", { name: "Restaurant prep board" })).toBeVisible();
  await expect(page.getByText("Consolidated packing slip")).toBeVisible();
  await page.getByRole("button", { name: "Request +5 min" }).first().click();
  await expect(page.getByText("+5 min", { exact: true })).toBeVisible();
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
  await expect(page.getByText(/SAMPLE DATA/)).toBeVisible();
});

test("expired MCP sessions offer re-auth without discarding squad state", async ({ page }) => {
  await page.route("**/api/mcp/status", route => route.fulfill({ json:{mode:"live",authenticated:true,tools:{},calls:[]} }));
  await page.route("**/api/dineout/restaurants**", route => route.fulfill({status:401,json:{detail:{message:"Swiggy MCP session expired",needsAuth:true}}}));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Maple Floor 4" })).toBeVisible();
  await page.getByRole("button", { name: /Squad Table/ }).click();
  await expect(page.getByRole("button", { name: "Re-authenticate" })).toBeVisible();
  await expect(page.getByText(/session expired/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "A table that fits the whole squad" })).toBeVisible();
});

test("proposal mock availability toggle ranks the next best restaurant", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Save & next/ }).click();
  await expect(page.getByRole("heading", { name: "One meal your squad can agree on" })).toBeVisible();
  const bestCard=page.locator("article").filter({has:page.getByText("BEST SQUAD FIT",{exact:true})}).first();
  const originalBest=(await bestCard.locator("h3").innerText()).trim();
  await page.getByLabel("Mock availability reason").selectOption("closed");
  await page.getByRole("checkbox", { name: "Simulate the leading restaurant unavailable" }).check();
  await expect(page.getByText(/restaurant closed; the agent will rank the next best restaurant/i)).toBeVisible();
  const nextBest=(await bestCard.locator("h3").innerText()).trim();
  expect(nextBest).not.toBe(originalBest);
  await page.getByRole("checkbox", { name: "Simulate the leading restaurant unavailable" }).uncheck();
  await expect(page.getByText("Availability restored.")).toBeVisible();
});

test("pitch mode guides eight steps with arrow keys and clean mode hides dev badges", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pitch mode · OFF" }).click();
  await expect(page.getByText(/Pitch step 1\/8/)).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByText(/Pitch step 2\/8/)).toBeVisible();
  await page.getByRole("button", { name: "Clean mode · OFF" }).click();
  await expect(page.getByText("MOCK", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Behind the scenes · MCP calls/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Next step" }).click();
  await expect(page.getByText(/Pitch step 3\/8/)).toBeVisible();
});
