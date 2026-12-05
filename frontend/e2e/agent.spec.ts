import { expect, test } from "@playwright/test";
import { loginAs, switchRole } from "./helpers";

test("the analyst runs the agent and sees the plan, the labels and the redacted conversation", async ({ page }) => {
  await loginAs(page, "Analyst");
  await page.getByRole("link", { name: "Run agent" }).first().click();
  await page.getByTestId("scenario-hv-weekly-mixed").click();
  await page.getByRole("button", { name: "Run agent" }).click();

  await expect(page).toHaveURL(/\/runs\/\d+$/);
  await expect(page.getByText("Recorded replay", { exact: true })).toBeVisible();
  const hold = page.getByTestId("action-SIM-2026-1011");
  await expect(hold).toContainText("Hold");
  await expect(hold).toContainText("Compensating control");
  await expect(hold).toContainText("✓ matches label");
  await expect(page.getByTestId("action-SIM-2026-1001")).toContainText("Waiting for approval");

  await expect(page.getByText("list_open_advisories").first()).toBeVisible();
  await page.getByText("What the model received").last().click();
  await expect(page.locator("mark").first()).toContainText(/\[(SECRET|EMAIL)_/);
});

test("the approver approves a deployment and the auditor sees deploy_patch in the log", async ({ page }) => {
  await loginAs(page, "Analyst");
  await page.goto("/agent");
  await page.getByTestId("scenario-hv-chrome-kev").click();
  await page.getByRole("button", { name: "Run agent" }).click();
  await expect(page.getByTestId("action-SIM-2026-1001")).toContainText("Waiting for approval");
  const runId = page.url().match(/\/runs\/(\d+)$/)?.[1];
  expect(runId).toBeTruthy();

  await switchRole(page, /Change approver/);
  await expect(page.getByTestId("current-user")).toContainText("Sam Whitfield");
  await page.getByRole("link", { name: /Approvals/ }).click();
  // Older runs wait for approval too: pin the card to this run, or a refetch can move it under the cursor.
  const card = page.getByTestId(`approval-run-${runId}`).getByTestId("action-SIM-2026-1001");
  await expect(card).toBeVisible();
  await card.getByPlaceholder("Comment for the audit log (optional)").fill("Exploited in the wild, go");
  await card.getByRole("button", { name: "Approve & deploy" }).click();

  const deployment = page.getByTestId("deployment").first();
  await expect(deployment).toContainText("chrome-156.0.7778.140");
  await expect(deployment).toContainText("Pilot");
  await expect(deployment).toContainText("installing");

  await switchRole(page, /Auditor/);
  await expect(page.getByTestId("current-user")).toContainText("Priya Raman");
  await page.getByRole("link", { name: "Audit log" }).click();
  await page.getByLabel("Filter by tool").selectOption("deploy_patch");
  await expect(page.getByTestId("tool-calls")).toContainText("by approver@harborview.example");
  await expect(page.getByTestId("decisions")).toContainText("Exploited in the wild, go");
});

test("only analysts can start a run", async ({ page }) => {
  await loginAs(page, "Approver");
  await page.goto("/agent");
  await expect(page.getByRole("button", { name: "Run agent" })).toBeDisabled();
  await expect(page.getByText("Only analysts start runs")).toBeVisible();
});
