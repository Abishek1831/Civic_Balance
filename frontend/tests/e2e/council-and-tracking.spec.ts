import { expect, test } from "@playwright/test";

test.describe("Youth Council Workflow, Project Tracking, Notifications, and Reports", () => {
  test("submits youth council recommendation, records mandatory municipal response, and verifies tracking labels", async ({
    page,
  }) => {
    // Youth Council submits a recommendation
    await page.goto("/login");
    await page.getByRole("button", { name: "Youth & Future Generations Council" }).click();
    await expect(page).toHaveURL(/\/youth-council$/);

    await page
      .getByLabel("Recommendation Summary")
      .fill("Add 2050 heatwave tree buffer around percolation pits");
    await page
      .getByLabel("Long-Term Climate Lens Notes")
      .fill("Protects future groundwater recharge and reduces urban heat island.");
    await page.getByRole("button", { name: "Submit Recommendation" }).click();

    await expect(page.getByTestId("council-recommendation-list")).toContainText(
      "Add 2050 heatwave tree buffer around percolation pits",
    );

    // Check notification bell
    await page.getByRole("button", { name: /Notifications/i }).click();
    await expect(page.getByRole("region", { name: "Notifications" })).toBeVisible();

    // Municipal Officer records mandatory response
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("button", { name: "Municipal Officer" }).click();
    await expect(page).toHaveURL(/\/municipal$/);

    const councilSection = page.getByTestId("municipal-council-section");
    await expect(councilSection).toContainText("Drainage First + Bio-Swale");
    await councilSection
      .getByLabel(/Response for Drainage First \+ Bio-Swale/i)
      .first()
      .fill("Accepted: tree buffer will be included in Phase 2 tender.");
    await councilSection.getByRole("button", { name: "Record Response" }).first().click();
    await expect(councilSection).toContainText(
      "Accepted: tree buffer will be included in Phase 2 tender.",
    );

    // Project Tracking page with distinct Estimated / Planned / Verified labels + CSV export
    await page.getByRole("link", { name: "Project Tracking" }).click();
    await expect(page).toHaveURL(/\/tracking$/);
    const projects = page.getByTestId("tracking-project-list");
    await expect(projects).toContainText("Rainwater Storage & Recharge");
    await expect(projects.getByText("Estimated", { exact: true })).toBeVisible();
    await expect(projects.getByText("Planned", { exact: true })).toBeVisible();
    await expect(projects.getByText("Verified", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Export CSV Report" }).click();
    await expect(page.getByText(/CSV report downloaded/i)).toBeVisible();
  });
});
