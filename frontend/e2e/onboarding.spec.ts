import { expect, test, type Page } from "@playwright/test";

import { latestEmailToken, PASSWORD, totp, unique } from "./helpers";

const shots = process.env.E2E_SCREENSHOTS; // directory, optional

async function snap(page: Page, name: string) {
  if (shots) await page.screenshot({ path: `${shots}/${name}.png`, fullPage: true });
}

async function signUpAndVerify(page: Page, name: string, email: string) {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await page.goto(`/verify-email?token=${latestEmailToken(email, "Verify")}`);
  await expect(page.getByText("Your email is confirmed.")).toBeVisible();
}

async function logIn(page: Page, email: string, next = "") {
  await page.goto(`/login${next ? `?next=${encodeURIComponent(next)}` : ""}`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
}

test("owner signs up, onboards a business, invites a teammate, turns on two-step sign-in", async ({ browser }) => {
  const id = unique();
  const ownerEmail = `owner-${id}@example.com`;
  const repEmail = `rep-${id}@example.com`;

  // ---------------- Owner: sign up and onboarding
  const ownerCtx = await browser.newContext({ viewport: { width: 1360, height: 900 }, timezoneId: "Africa/Lagos" });
  const owner = await ownerCtx.newPage();

  await owner.goto("/login");
  await snap(owner, "01-login");
  await signUpAndVerify(owner, "Adaeze Okafor", ownerEmail);
  await logIn(owner, ownerEmail);

  await expect(owner).toHaveURL(/\/onboarding/);
  await expect(owner.getByRole("heading", { name: "Tell us about your business" })).toBeVisible();
  await owner.getByRole("button", { name: "Continue" }).click();
  await expect(owner.getByText("Enter the name customers know you by.")).toBeVisible();
  await owner.getByLabel("Business name").fill("Adaeze Fabrics");
  await owner.getByLabel("Fashion and clothing").check();
  await snap(owner, "02-onboarding-business");
  await owner.getByRole("button", { name: "Continue" }).click();

  // Country is guessed from the browser time zone (Africa/Lagos → Nigeria).
  await expect(owner.getByLabel("Country")).toHaveValue("NG");
  await expect(owner.getByLabel("Currency")).toHaveValue("NGN");
  await expect(owner.getByLabel("Time zone")).toHaveValue("Africa/Lagos");
  await snap(owner, "03-onboarding-location");
  await owner.getByRole("button", { name: "Continue" }).click();

  await expect(owner.getByRole("heading", { name: "Check your details" })).toBeVisible();
  await snap(owner, "04-onboarding-review");
  await owner.getByRole("button", { name: "Create business" }).click();

  await expect(owner).toHaveURL(/\/b\/[0-9a-f-]+\?welcome=1/);
  await expect(owner.getByText("Your business is set up.")).toBeVisible();
  await expect(owner.getByRole("heading", { name: /Good (morning|afternoon|evening), Adaeze/ })).toBeVisible();
  await expect(owner.getByText("Adaeze Fabrics is set up to sell in Nigeria in NGN.")).toBeVisible();
  await snap(owner, "05-home");
  const businessUrl = owner.url().split("?")[0];

  // ---------------- Invite a sales rep
  await owner.getByRole("link", { name: "Team", exact: true }).click();
  await owner.getByRole("button", { name: "Invite someone" }).click();
  await owner.getByRole("dialog").getByLabel("Email").fill(repEmail);
  await owner.getByRole("dialog").getByLabel("Role").selectOption({ label: "Sales Representative" });
  await owner.getByRole("button", { name: "Send invitation" }).click();
  await expect(owner.getByText(`Invitation sent to ${repEmail}.`)).toBeVisible();
  await expect(owner.getByRole("heading", { name: "Waiting to join" })).toBeVisible();
  await expect(owner.getByText(repEmail, { exact: true })).toBeVisible();
  await snap(owner, "06-team");

  // ---------------- Rep accepts (signs up first, then opens the invitation link)
  const repCtx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true });
  const rep = await repCtx.newPage();
  await signUpAndVerify(rep, "Tunde Bello", repEmail);
  const inviteToken = latestEmailToken(repEmail, "invited");
  await rep.goto(`/invitations/accept?token=${inviteToken}`);
  await rep.getByRole("button", { name: "Accept invitation" }).click();
  await expect(rep).toHaveURL(/\/login\?next=/); // not signed in yet → sent to log in, then back
  await rep.getByLabel("Email").fill(repEmail);
  await rep.getByLabel("Password").fill(PASSWORD);
  await rep.getByRole("button", { name: "Log in" }).click();
  await rep.getByRole("button", { name: "Accept invitation" }).click();
  await expect(rep).toHaveURL(/\/b\/[0-9a-f-]+\?joined=1/);
  await expect(rep.getByText("You've joined the team.")).toBeVisible();
  await snap(rep, "07-mobile-home-rep");
  // A sales rep can't see team settings.
  await rep.getByRole("button", { name: "Menu" }).click();
  await expect(rep.getByRole("link", { name: "Business details" })).toBeVisible();
  await expect(rep.getByRole("link", { name: "Team", exact: true })).toHaveCount(0);
  await snap(rep, "08-mobile-menu-rep");

  // ---------------- Owner promotes the rep; sees it in Activity with an intact record
  await owner.reload();
  const roleSelect = owner.getByLabel("Role for Tunde Bello");
  await roleSelect.selectOption({ label: "Manager" });
  await expect(owner.getByText("Tunde Bello is now manager.")).toBeVisible();
  await owner.getByRole("link", { name: "Activity" }).click();
  await expect(owner.getByText("changed a member's role")).toBeVisible();
  await owner.getByRole("button", { name: "Check the record is intact" }).click();
  await expect(owner.getByRole("status").filter({ hasText: "The record is intact" })).toBeVisible();
  await snap(owner, "09-activity");

  // ---------------- Roles page
  await owner.getByRole("link", { name: "Roles" }).click();
  await expect(owner.getByRole("heading", { name: "Roles" })).toBeVisible();
  await expect(owner.getByText("Full control, including ownership.")).toBeVisible();
  await snap(owner, "10-roles");

  // ---------------- Two-step sign-in
  await owner.getByRole("link", { name: "Account and security" }).click();
  await owner.getByRole("button", { name: "Turn on two-step sign-in" }).click();
  const secret = (await owner.locator("code").first().innerText()).trim();
  await snap(owner, "11-mfa-scan");
  await owner.getByLabel("2. Enter the 6-digit code it shows").fill(totp(secret));
  await owner.getByRole("button", { name: "Turn on", exact: true }).click();
  await expect(owner.getByText("Save these recovery codes")).toBeVisible();
  await owner.getByRole("button", { name: "I've saved them" }).click();
  await expect(owner.getByText("On", { exact: true })).toBeVisible();

  // Log out, log back in: the code is now required. Use the next 30 s step (replay of the
  // enrolment code is refused by design).
  await owner.goto(businessUrl);
  await owner.getByRole("button", { name: "Log out" }).click();
  await expect(owner).toHaveURL(/\/login/);
  await logIn(owner, ownerEmail);
  await expect(owner).toHaveURL(/\/login\/verify/);
  await snap(owner, "12-mfa-verify");
  await owner.getByLabel("6-digit code").fill(totp(secret, 1));
  await owner.getByRole("button", { name: "Continue" }).click();
  await expect(owner).toHaveURL(/\/b\/[0-9a-f-]+$/);

  await ownerCtx.close();
  await repCtx.close();
});

test("signed-out visitors are sent to log in and back", async ({ page }) => {
  await page.goto("/b/0192f0a0-0000-7000-8000-000000000000/settings/team");
  await expect(page).toHaveURL(/\/login\?next=%2Fb%2F/);
});

test("a business you don't belong to shows a clear message", async ({ page }) => {
  const email = `stranger-${unique()}@example.com`;
  await signUpAndVerify(page, "Stranger", email);
  await logIn(page, email);
  await expect(page).toHaveURL(/\/onboarding/);
  await page.goto("/b/0192f0a0-0000-7000-8000-000000000000");
  await expect(page.getByText("This business doesn't exist, or you're not a member of it.")).toBeVisible();
});
