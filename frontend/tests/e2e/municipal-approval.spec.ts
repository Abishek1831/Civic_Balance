import { expect, test } from "@playwright/test";

test.describe("Municipal Approval Console and Public Decision Log", () => {
  test("requires written reason, approves a plan, and appends it to the public decision log", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Municipal Officer" }).click();
    await expect(page).toHaveURL(/\/municipal$/);

    const list = page.getByTestId("municipal-plan-list");
    const topPlan = list.locator("article").first();
    await expect(topPlan).toContainText("Drainage First + Bio-Swale");

    // Inspect Storm Test & ScoreCard evidence
    await topPlan.getByRole("button", { name: "Inspect Evidence" }).click();
    const evidenceDialog = page.getByRole("dialog", { name: /Storm Test Replay and ScoreCard/i });
    await expect(evidenceDialog).toBeVisible();
    await evidenceDialog.getByRole("button", { name: "Close" }).click();

    // Attempt approval without reason -> blocked by mandatory reason validation
    await topPlan.getByRole("button", { name: "Approve" }).click();
    const decisionDialog = page.getByRole("dialog", { name: /Record Municipal Decision/i });
    await decisionDialog.getByRole("button", { name: "Confirm Decision" }).click();
    await expect(decisionDialog.getByText(/written reason is mandatory/i)).toBeVisible();

    // Provide written reason and confirm
    await decisionDialog
      .getByLabel(/Written reason/i)
      .fill("Reduces lowland flooding in Ward 01 with highest equity reach.");
    await decisionDialog.getByRole("button", { name: "Confirm Decision" }).click();
    await expect(decisionDialog).toBeHidden();
    await expect(topPlan).toContainText("approved");

    // Verify in public decision log
    await page.getByRole("link", { name: /View Public Decision Log/i }).click();
    await expect(page).toHaveURL(/\/decisions$/);
    const logList = page.getByTestId("decision-log-list");
    await expect(logList.locator("article").first()).toContainText("Drainage First + Bio-Swale");
    await expect(logList.locator("article").first()).toContainText(
      "Reduces lowland flooding in Ward 01 with highest equity reach.",
    );
  });
});
