import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("login page shows the API status and a button per organization and role", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByTestId("api-status")).toContainText("API online");
  for (const role of ["Analyst", "Approver", "Auditor"]) {
    await expect(page.getByRole("button", { name: new RegExp(`Log in as ${role}`) })).toHaveCount(2);
  }
});

test("a wrong password is refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder("Email").fill("analyst@harborview.example");
  await page.getByPlaceholder("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Incorrect email or password")).toBeVisible();
});

test("protected pages redirect to login after logout", async ({ page }) => {
  await loginAs(page, "Analyst");
  await expect(page.getByTestId("current-user")).toContainText("Dana Ortiz");
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/runs");
  await expect(page).toHaveURL(/\/login$/);
});
