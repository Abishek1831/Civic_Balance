import { expect, test } from "@playwright/test";

test.describe("Auth, role routing, and ward selector", () => {
  test("renders landing page at / and navigates to /login for unauthenticated protected routes", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Plan Together/i })).toBeVisible();
    await page.getByRole("link", { name: "Try Live Demo" }).first().click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: /sign in to your ward/i })).toBeVisible();

    await page.goto("/resident");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("resident signs in, selects a ward, and is blocked from municipal/analyst routes", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();

    await expect(page).toHaveURL(/\/resident$/);
    await expect(page.getByRole("heading", { name: "Resident Ward Home" })).toBeVisible();

    await page.getByRole("button", { name: /Ward 03/i }).click();
    await expect(page.getByRole("complementary").getByText("Ward 03 · Dry Ridge")).toBeVisible();

    await page.goto("/municipal");
    await expect(page.getByText("403 · Access Restricted")).toBeVisible();
    await page.getByRole("link", { name: /Go to my Resident home/i }).click();
    await expect(page).toHaveURL(/\/resident$/);

    await page.goto("/analyst");
    await expect(page.getByText("403 · Access Restricted")).toBeVisible();
  });

  test("registers a new youth council member and signs out", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Register" }).click();
    await page.getByLabel("Full name").fill("Meena R.");
    await page.getByLabel("Email").fill("meena@wardwise.local");
    await page.getByLabel("Password").fill("secret123");
    await page.getByLabel("Role").selectOption("youth_council");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page).toHaveURL(/\/youth-council$/);
    await expect(page.getByText("Meena R.")).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login$/);
  });

  test("municipal and analyst roles route to their respective consoles", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Municipal Officer" }).click();
    await expect(page).toHaveURL(/\/municipal$/);
    await expect(page.getByRole("heading", { name: "Municipal Approval Console" })).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("button", { name: "Policy & GIS Analyst" }).click();
    await expect(page).toHaveURL(/\/analyst$/);
    await expect(
      page.getByRole("heading", { name: "Policy & GIS Analyst Workspace" }),
    ).toBeVisible();
  });
});
