import { expect, test } from "@playwright/test";

test.describe("Mobile responsiveness (390x844)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("landing, resident home, and builder fit without horizontal overflow on mobile", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Plan Together/i })).toBeVisible();
    const landingOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(landingOverflow).toBe(false);

    await page.getByRole("link", { name: "Try Live Demo" }).first().click();
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    const residentOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(residentOverflow).toBe(false);

    await page.getByRole("link", { name: "Open Community Builder" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01$/);
    await expect(page.getByTestId("village-canvas")).toBeVisible();

    const builderOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(builderOverflow).toBe(false);
  });
});
