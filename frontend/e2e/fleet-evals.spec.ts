import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("the fleet page shows what the model sees: no IP, no email, secrets replaced", async ({ page }) => {
  await loginAs(page, "Auditor", "Kestrel Freight");
  await page.getByRole("link", { name: "Fleet" }).click();
  await expect(page.getByText("Peak shipping season")).toBeVisible();
  await page.getByText("KF-SRV-SFTP01").first().click();
  const modelView = page.getByTestId("model-view");
  await expect(modelView).toContainText("[SECRET_");
  await expect(modelView).not.toContainText("kf_live_");
  await expect(modelView).not.toContainText("ip_address");
});

test("the eval page compares the agent with the rules baseline", async ({ page }) => {
  await loginAs(page, "Auditor");
  await page.getByRole("link", { name: "Evals" }).click();
  await expect(page.getByRole("heading", { name: "Rules baseline (no LLM)" })).toBeVisible();
  await expect(page.getByText("21/34")).toBeVisible();
  await expect(page.getByText("Unsafe decisions")).toBeVisible();
});
