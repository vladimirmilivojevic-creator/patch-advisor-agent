import { expect, type Page } from "@playwright/test";

type Org = "Harborview Dental Group" | "Kestrel Freight";

export async function loginAs(
  page: Page,
  role: "Analyst" | "Approver" | "Auditor",
  org: Org = "Harborview Dental Group",
) {
  await page.goto("/login");
  await page.getByRole("button", { name: `Log in as ${role} (${org})` }).click();
  await expect(page.getByTestId("current-user")).toContainText(org);
}

export async function switchRole(page: Page, label: RegExp) {
  await page.getByLabel("Switch role").selectOption({ label: await optionLabel(page, label) });
}

async function optionLabel(page: Page, label: RegExp) {
  const options = await page.getByLabel("Switch role").locator("option").allTextContents();
  const match = options.find((text) => label.test(text));
  if (!match) throw new Error(`No role option matches ${label}`);
  return match;
}
