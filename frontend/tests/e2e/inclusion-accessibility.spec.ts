import { expect, test } from "@playwright/test";

test.describe("Inclusion and Accessibility (Tamil/English, Simple Mode, Community-Hall Mode)", () => {
  test("switches between English and Tamil, enables Simple Mode and Community-Hall Mode", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: "Resident" }).click();
    await expect(page).toHaveURL(/\/resident$/);

    // Switch to Tamil on Resident Home
    await page.getByRole("button", { name: "தமிழ்" }).click();
    await expect(
      page.getByRole("heading", { name: "குடியிருப்பாளர் வார்டு முகப்பு" }),
    ).toBeVisible();

    // Open Community Builder in Tamil
    await page.getByRole("link", { name: "சமூகத் திட்டமிடலைத் திற" }).click();
    await expect(page).toHaveURL(/\/builder\?wardId=ward-01$/);
    await expect(page.getByText(/வசதிகள் \(10\)/)).toBeVisible();

    // Enable Simple Mode -> reduces to 4 essential facilities and shows plain-language prompt
    await page.getByRole("button", { name: "எளிய முறை" }).click();
    await expect(page.getByText(/வசதிகள் \(4\)/)).toBeVisible();
    await expect(page.getByTestId("simple-mode-prompt")).toContainText(
      "மழை பெய்யும்போது எங்கே தண்ணீர் தேங்குகிறது?",
    );

    // Enable Community-Hall Mode -> sets data-community-hall="true"
    await page.getByRole("button", { name: "சமூகக் கூட முறை" }).click();
    await expect(page.locator('[data-community-hall="true"]')).toBeVisible();

    // Switch back to English
    await page.getByRole("button", { name: "EN" }).click();
    await expect(page.getByText(/Facilities \(4\)/)).toBeVisible();
  });
});
