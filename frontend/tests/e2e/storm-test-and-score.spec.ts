import { expect, test } from "@playwright/test";

test.describe("Storm Test Replay and Explainable ScoreCard", () => {
  test("runs Storm Test, plays before/after replay, and displays 5-component ScoreCard", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    await page.getByRole("link", { name: "Open Community Builder" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01$/);

    // Place a Storm Drain on tile (8, 7)
    await page.getByLabel("Target tile X").fill("8");
    await page.getByLabel("Target tile Y").fill("7");
    await page.getByRole("button", { name: "Place on Tile" }).click();

    // Run Storm Test
    await page.getByRole("button", { name: "Run Storm Test" }).click();
    const dialog = page.getByRole("dialog", { name: /Storm Test Replay and ScoreCard/i });
    await expect(dialog).toBeVisible();

    // Verify Simulated Estimate labels and replay controls
    await expect(dialog.getByText("Simulated Estimate").first()).toBeVisible();
    await expect(dialog.getByText("Before Plan (Baseline)")).toBeVisible();
    await expect(dialog.getByText("After Plan (Simulated)")).toBeVisible();
    await dialog.getByRole("button", { name: "Pause" }).click();
    await expect(dialog.getByRole("button", { name: "Play" })).toBeVisible();

    // Verify 5 weighted ScoreCard components
    await expect(dialog.getByText("Impact (35%)")).toBeVisible();
    await expect(dialog.getByText("Feasibility (25%)")).toBeVisible();
    await expect(dialog.getByText("Equity (20%)")).toBeVisible();
    await expect(dialog.getByText("Environment (10%)")).toBeVisible();
    await expect(dialog.getByText("Community Support (10%)")).toBeVisible();

    await dialog.getByRole("button", { name: "Close" }).click();
    await expect(dialog).toBeHidden();
  });
});
