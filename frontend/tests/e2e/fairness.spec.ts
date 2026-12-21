import { expect, test } from "@playwright/test";

test.describe("Fairness Audit, What-If Budget Slider, and City Leaflet Map", () => {
  test("renders Leaflet city map, shows low-budget warnings, and updates on what-if slider", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Policy & GIS Analyst" }).click();
    await expect(page).toHaveURL(/\/analyst$/);

    await page.getByRole("link", { name: "Fairness Audit" }).click();
    await expect(page).toHaveURL(/\/fairness$/);

    // City Leaflet map renders and toggles Selected Plans / All Plans
    await expect(page.getByTestId("city-leaflet-map")).toBeVisible();
    await page.getByRole("button", { name: "All Plans" }).click();
    await expect(page.getByRole("button", { name: "All Plans" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    // At Rs 10 lakh baseline, imbalance warnings appear
    await expect(page.getByTestId("fairness-warnings")).toContainText(
      /High-need wards with zero funded plans/i,
    );

    // Move What-If Budget Slider to Rs 50 lakh
    const slider = page.getByLabel("What-if budget slider");
    await slider.fill("50");
    await slider.dispatchEvent("change");

    await expect(page.getByText("Rs 50 lakh")).toBeVisible();
    await expect(page.getByTestId("what-if-summary")).toContainText(/Newly funded/i);
  });
});
