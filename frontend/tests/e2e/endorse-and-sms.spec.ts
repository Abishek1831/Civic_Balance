import { expect, test } from "@playwright/test";

test.describe("Quadratic Endorsements, Multilingual Comments, and SMS Simulator", () => {
  test("enforces quadratic cost & cap, posts Tamil comments, and logs simulated SMS", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    await page.getByRole("link", { name: "View Ward Leaderboard" }).click();
    await page.getByRole("link", { name: "Endorse & Discuss" }).first().click();
    await expect(page).toHaveURL(/\/plans\/plan-w01-drainage$/);

    // Quadratic cost & cap enforcement
    await expect(page.getByTestId("credit-balance")).toContainText("25 / 25 credits left");
    await page.getByLabel("Votes to cast").fill("5");
    await expect(page.getByText(/Exceeds per-plan cap of 4 votes/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /Submit 5 Vote/i })).toBeDisabled();

    // Submit 3 votes -> 9 credits
    await page.getByLabel("Votes to cast").fill("3");
    await expect(page.getByTestId("quadratic-cost")).toContainText("Cost: 3² = 9 credits");
    await page.getByRole("button", { name: /Submit 3 Vote\(s\) \(9 Credits\)/i }).click();
    await expect(page.getByTestId("credit-balance")).toContainText("16 / 25 credits left");

    // Post Tamil comment
    await page.getByLabel("Comment language").selectOption("ta");
    await page.getByLabel("Comment text").fill("மழைநீர் வடிகால் மிகவும் பயனுள்ளது.");
    await page.getByRole("button", { name: "Post Comment" }).click();
    await expect(page.getByTestId("comment-list")).toContainText("மழைநீர் வடிகால் மிகவும் பயனுள்ளது.");

    // SMS Simulator
    await page.getByRole("link", { name: "SMS Simulator" }).click();
    await expect(page).toHaveURL(/\/sms-simulator$/);
    await expect(page.getByText(/Simulated Gateway/i)).toBeVisible();
    await page.getByRole("button", { name: "Simulate SMS" }).click();
    await expect(page.getByTestId("sms-log")).toContainText("ENDORSE W01-A 2");
    await expect(page.getByTestId("sms-log")).toContainText("Simulated");
  });
});
