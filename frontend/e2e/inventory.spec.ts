import { expect, test } from "@playwright/test";

test("redirects unauthenticated user to login and switches language", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: /Sign in/i })).toBeVisible();

  await page.getByLabel(/Language/i).selectOption("hi");
  await expect(page.getByRole("heading", { name: /साइन इन/i })).toBeVisible();

  await page.getByLabel(/भाषा/i).selectOption("gu");
  await expect(page.getByRole("heading", { name: /સાઇન ઇન/i })).toBeVisible();
});
