import { expect, test } from "@playwright/test";

test.describe("WARDWISE Portfolio Optimizer", () => {
  test("blocks residents and lets analysts compare Scenarios A/B/C and see infeasibility", async ({
    page,
  }) => {
    // Resident is blocked
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);
    await page.goto("/optimizer");
    await expect(page.getByText("403 · Access Restricted")).toBeVisible();

    // Sign out and sign in as Analyst
    await page.getByRole("link", { name: /Go to my Resident home/i }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("button", { name: "Policy & GIS Analyst" }).click();
    await expect(page).toHaveURL(/\/analyst$/);

    await page.getByRole("link", { name: "WARDWISE Optimizer" }).click();
    await expect(page).toHaveURL(/\/optimizer$/);

    // Scenarios A, B, C render side by side with explanation
    const grid = page.getByTestId("scenario-grid");
    await expect(grid.getByText("Scenario A · Popularity")).toBeVisible();
    await expect(grid.getByText("Scenario B · Need Only")).toBeVisible();
    await expect(grid.getByText("Scenario C · Balanced WARDWISE (Recommended)")).toBeVisible();

    // Trigger infeasible constraint (Rs 5 lakh budget with 4 required wards)
    await page.getByLabel("Total budget in lakhs").fill("5");
    await page.getByLabel("Minimum high-need wards").fill("4");
    await page.getByRole("button", { name: "Run WARDWISE Optimizer" }).click();

    const banner = page.getByTestId("infeasibility-banner");
    await expect(banner).toBeVisible();
    await expect(banner).toContainText(/Conflicting constraint/i);
  });
});
