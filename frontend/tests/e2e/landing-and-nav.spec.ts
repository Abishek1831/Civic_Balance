import { expect, test } from "@playwright/test";

test.describe("Landing page and navigation smoke checks", () => {
  test("displays hero, navigation links, and workflow section", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("link", { name: /CIVIC-BALANCE/i }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "How It Works" })).toBeVisible();
    await expect(page.getByRole("link", { name: "WARDWISE Engine" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Try Live Demo" }).first()).toBeVisible();
  });

  test("redirects unauthenticated access to protected routes to /login", async ({ page }) => {
    for (const route of ["/builder", "/leaderboard", "/optimizer", "/fairness"]) {
      await page.goto(route);
      await expect(page).toHaveURL(/\/login$/);
    }
    await expect(page.getByRole("button", { name: "Register" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" }).first()).toBeVisible();
  });
});
