import { expect, test } from "@playwright/test";

test.describe("Community Builder village workspace", () => {
  test("validates placements, supports undo/redo, enforces hard gates, and submits a valid plan", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    await page.getByRole("link", { name: "Open Community Builder" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01$/);

    await expect(page.getByTestId("village-canvas")).toBeVisible();
    await expect(page.getByText(/Builders: 0 \/ 3 busy/)).toBeVisible();
    await expect(page.getByText("Rs 12.00 L left")).toBeVisible();

    // Hard gate: empty plan cannot be submitted
    await page.getByRole("button", { name: "Submit Plan" }).click();
    await expect(page.getByText("Add at least one intervention before submitting.")).toBeVisible();

    // Invalid tile (2, 2) is private building -> red validity indicator with icon + text
    await page.getByLabel("Target tile X").fill("2");
    await page.getByLabel("Target tile Y").fill("2");
    await expect(page.getByTestId("placement-validity").locator("svg")).toBeVisible();
    await expect(page.getByTestId("placement-validity")).toContainText(
      "Private land — public land only",
    );

    // Valid tile (8, 7) -> green validity indicator, place Storm Drain
    await page.getByLabel("Target tile X").fill("8");
    await page.getByLabel("Target tile Y").fill("7");
    await expect(page.getByTestId("placement-validity").locator("svg")).toBeVisible();
    await expect(page.getByTestId("placement-validity")).toContainText("Valid public land");
    await page.getByRole("button", { name: "Place on Tile" }).click();
    await expect(page.getByText(/Builders: 1 \/ 3 busy/)).toBeVisible();

    // Search facilities sidebar for Bio-Swale and place on (9, 7)
    await page.getByLabel("Search facilities").fill("Bio");
    await page.getByRole("button", { name: /Bio-Swale/i }).click();
    await page.getByLabel("Search facilities").fill("");
    await page.getByLabel("Target tile X").fill("9");
    await page.getByLabel("Target tile Y").fill("7");
    await page.getByRole("button", { name: "Place on Tile" }).click();
    await expect(page.getByText(/Builders: 2 \/ 3 busy/)).toBeVisible();

    // Undo and Redo
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText(/Builders: 1 \/ 3 busy/)).toBeVisible();
    await page.getByRole("button", { name: "Redo" }).click();
    await expect(page.getByText(/Builders: 2 \/ 3 busy/)).toBeVisible();

    // Save draft and submit
    await page.getByRole("button", { name: "Save Draft" }).click();
    await expect(page.getByText(/Draft saved\./)).toBeVisible();

    // Switch to Real Map (OSM) view and back to Village 2.5D
    await page.getByRole("button", { name: "Real Map" }).click();
    await expect(page.getByTestId("real-ward-map")).toBeVisible();
    await expect(page.getByText("OSM Basemap · Synthetic Grid")).toBeVisible();
    await page.getByRole("button", { name: "Village 2.5D" }).click();
    await expect(page.getByTestId("village-canvas")).toBeVisible();

    await page.getByRole("button", { name: "Submit Plan" }).click();
    await expect(page.getByText(/Plan submitted \(submitted\)!/)).toBeVisible();
  });
});
