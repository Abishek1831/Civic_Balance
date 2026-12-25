import { expect, test } from "@playwright/test";

test.describe("Live Stack E2E (Next.js + FastAPI + PostGIS)", () => {
  test.skip(process.env.LIVE_STACK !== "1", "Set LIVE_STACK=1 to run against live Docker stack");

  test("verifies live auth, ward twin, Storm Test, leaderboard, optimizer, and fairness", async ({
    page,
  }) => {
    // 1. Landing -> Login
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Plan Together/i })).toBeVisible();
    await page.getByRole("link", { name: "Try Live Demo" }).first().click();
    await expect(page).toHaveURL(/\/login$/);

    // 2. Resident live login -> /resident
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);
    await expect(page.getByText(/Ward 01 · Lowland Basin/i).first()).toBeVisible();

    // 3. Community Builder -> live twin & catalogue -> Storm Test
    await page.getByRole("link", { name: "Open Community Builder" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01$/);
    await expect(page.getByTestId("village-canvas")).toBeVisible();

    await page.getByLabel("Target tile X").fill("1");
    await page.getByLabel("Target tile Y").fill("0");
    await page.getByRole("button", { name: "Place on Tile" }).click();

    await page.getByRole("button", { name: "Run Storm Test" }).click();
    const dialog = page.getByRole("dialog", { name: /Storm Test Replay and ScoreCard/i });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText("Simulated Estimate").first()).toBeVisible();
    await expect(dialog.getByText("Impact (35%)")).toBeVisible();
    await dialog.getByRole("button", { name: "Close" }).click();

    // 4. Leaderboard
    await page.getByRole("link", { name: "Wards" }).click();
    await page.getByRole("link", { name: "Leaderboard", exact: true }).click();
    await expect(page).toHaveURL(/\/leaderboard$/);
    await expect(page.getByTestId("leaderboard-list").locator("article").first()).toBeVisible();

    // 5. Municipal Officer -> Optimizer & Fairness
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("button", { name: "Municipal Officer" }).click();
    await expect(page).toHaveURL(/\/municipal$/);
    await expect(page.getByTestId("municipal-plan-list").locator("article").first()).toBeVisible();

    await page.getByRole("link", { name: "WARDWISE Optimizer" }).click();
    await expect(page).toHaveURL(/\/optimizer$/);
    await expect(page.getByTestId("scenario-grid")).toBeVisible();

    await page.getByRole("link", { name: "Fairness Audit" }).click();
    await expect(page).toHaveURL(/\/fairness$/);
    await expect(page.getByTestId("city-leaflet-map")).toBeVisible();
  });
});
