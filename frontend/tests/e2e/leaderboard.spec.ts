import { expect, test } from "@playwright/test";

test.describe("Ward Leaderboard, Plan Comparison, and Forking", () => {
  test("sorts plans, compares two plans side by side, and forks a plan into the builder", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    await page.getByRole("link", { name: "View Ward Leaderboard" }).click();
    await expect(page).toHaveURL(/\/leaderboard$/);

    const list = page.getByTestId("leaderboard-list");
    await expect(list.locator("article").first()).toContainText("Drainage First + Bio-Swale");

    // Sort by Community Support -> Road Repair & Pocket Park (95 votes) moves to #1
    await page.getByLabel("Sort leaderboard").selectOption("support");
    await expect(list.locator("article").first()).toContainText("Road Repair & Pocket Park");

    // Compare two plans side by side
    const checkboxes = list.getByRole("checkbox", { name: "Compare" });
    await checkboxes.nth(0).check();
    await checkboxes.nth(1).check();
    const comparison = page.getByRole("region", { name: /Side-by-side plan comparison/i });
    await expect(comparison).toBeVisible();
    await expect(comparison).toContainText("Total Plan Score");

    // Fork the top plan into the Community Builder
    await list.locator("article").first().getByRole("link", { name: "Fork Plan" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01&forkPlanId=/);
    await expect(page.getByText(/Builders: 3 \/ 3 busy/)).toBeVisible();
  });
});
