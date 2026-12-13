import { expect, test } from "@playwright/test";

async function activeDomain(page, name) {
  await page.getByRole("link", { name: "My domains", exact: true }).click();
  await page.getByRole("button", { name: "Add domain", exact: true }).click();
  const editor = page.getByRole("dialog");
  await editor.getByRole("textbox", { name: "Domain name", exact: true }).fill(name);
  await editor.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByText(`_fireploy-verify.${name}`)).toBeVisible();
  await page.getByRole("button", { name: "Verify now" }).click();
  await expect(page.getByText(/TXT record not detected yet/)).toBeVisible();
  await page.getByRole("button", { name: "Verify now" }).click();
  await expect(page.getByText("Hosting setup is in progress.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Verify now" }).click();
  await expect(page.getByText("The domain is active.", { exact: true })).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
});

test("ZIP project, deployment polling, and plain-text logs", async ({ page }) => {
  await page.getByRole("button", { name: "New project" }).click();
  const wizard = page.getByRole("dialog");
  await wizard.getByRole("radio", { name: /Static site/ }).check();
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("ZIP archive").setInputFiles({
    name: "site.zip", mimeType: "application/zip",
    buffer: Buffer.from("UEsFBgAAAAAAAAAAAAAAAAAAAAAAAA==", "base64"),
  });
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("Project name").fill("Demo project");
  await wizard.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Demo project" })).toBeVisible();
  await expect(page).toHaveURL(/\/dashboard\/projects\/[0-9a-f-]{36}\/deployments$/);
  await page.getByRole("button", { name: "Deploy now" }).click();
  await expect(page.getByRole("button", { name: /Running/ })).toBeVisible();
  const logs = page.getByLabel("Deployment logs");
  await expect(logs).toContainText("Preparing workspace", { timeout: 20_000 });
  await expect(logs).toContainText("Deployment complete", { timeout: 20_000 });
  await expect(logs).not.toContainText("\x1b");
  await expect(page.getByText("ad37e580", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download", exact: true }).click();
  expect((await download).suggestedFilename()).toMatch(/deployment-\d+\.log/);
});

test("Git projects display the cloned commit and pull changes", async ({ page }) => {
  await page.goto("/dashboard?demo=staff");
  await page.getByRole("button", { name: "New project" }).click();
  const wizard = page.getByRole("dialog");
  await wizard.getByRole("radio", { name: /Static site/ }).check();
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("Source", { exact: true }).selectOption("git");
  await wizard.getByLabel("Repository URL").fill("https://github.com/example/project");
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("Project name").fill("Git demo");
  await expect(wizard.getByText("git-demo.sites.example.test", { exact: true })).toBeVisible();
  await wizard.getByLabel("Default project domain").fill("testwebsite");
  await wizard.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard\/projects\/[0-9a-f-]{36}$/);
  const projectUrl = page.url();
  await expect(page.getByText("testwebsite.sites.example.test", { exact: true })).toBeVisible();
  await expect(page.getByText(/^www\/users\/\d+\/project-\d+$/)).toHaveCount(3);
  await expect(page.getByText("a11ce001", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Deployments", exact: true }).click();
  await page.getByRole("button", { name: "Review deployment source" }).click();
  const review = page.getByRole("dialog");
  await expect(review.getByText(/^a11ce001[0-9a-f]{32}$/)).toBeVisible();
  await review.getByRole("button", { name: "Approve this revision" }).click();
  await expect(page.getByText("This revision is approved for deployment.")).toBeVisible();
  await page.getByRole("button", { name: "Overview", exact: true }).click();
  const checkout = page.getByRole("button", { name: "Copy Git checkout path" });
  await expect(checkout).toBeVisible();
  await page.getByRole("button", { name: "Pull changes" }).click();
  await expect(page.getByText("a11ce002", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page).toHaveURL(`${projectUrl}/settings`);
  await page.goBack();
  await expect(page).toHaveURL(projectUrl);
  await expect(page.getByText("a11ce002", { exact: true })).toBeVisible();
  await expect(checkout).toBeVisible();
});

test("a member can attach a managed database and switch to an external connection", async ({ page }) => {
  await page.getByRole("link", { name: "My databases", exact: true }).click();
  await page.getByRole("button", { name: "Create MySQL database", exact: true }).click();
  await page.getByLabel("Connection label").fill("My Laravel database");
  await page.getByRole("button", { name: "Save changes", exact: true }).click();
  await expect(page.getByText("My Laravel database", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Projects", exact: true }).click();
  await page.getByRole("button", { name: "New project" }).click();
  const wizard = page.getByRole("dialog");
  await wizard.getByRole("radio", { name: /Laravel/ }).check();
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("Source", { exact: true }).selectOption("git");
  await wizard.getByLabel("Repository URL").fill("https://github.com/example/project");
  await wizard.getByRole("button", { name: "Continue" }).click();
  await wizard.getByLabel("Project name").fill("Database project");
  await wizard.getByLabel("Project database").selectOption({ label: "My Laravel database" });
  await wizard.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Database project" })).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByRole("button", { name: "Connect external MySQL" }).click();
  await page.getByLabel("Connection label").fill("Remote database");
  await page.getByLabel("Database host").fill("db.example.test");
  await page.getByLabel("Database name").fill("remote_app");
  await page.getByLabel("Database username").fill("remote_user");
  await page.getByLabel("Database password").fill("test-password");
  await page.getByRole("button", { name: "Save changes", exact: true }).last().click();
  await expect(page.getByLabel("Project database").locator("option:checked")).toHaveText("Remote database");
  await page.getByRole("button", { name: "Save project database" }).click();
  await expect(page.getByText("Changes saved. Refreshing the resource list.", { exact: true })).toBeVisible();
});

test("domain verification handles TXT propagation and provisioning", async ({ page }) => {
  await activeDomain(page, "test.example");
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page.getByText(/settings apply on the next deployment/i)).toBeVisible();
});

test("add and edit a DNS record with the original record name", async ({ page }) => {
  await activeDomain(page, "dns.example");
  await page.getByRole("button", { name: "DNS", exact: true }).click();
  await expect(page.getByLabel("Read only")).toBeVisible();
  await page.getByRole("button", { name: "Add DNS record" }).click();
  const editor = page.getByRole("dialog");
  await editor.getByRole("textbox", { name: "Name", exact: true }).fill("www");
  await editor.getByRole("textbox", { name: "Value", exact: true }).fill("192.0.2.4");
  await editor.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("192.0.2.4", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit DNS record" }).click();
  await page.getByLabel("Value", { exact: true }).fill("192.0.2.5");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("192.0.2.5", { exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "www", exact: true })).toBeVisible();
});

test("staff catalog is usable in a mobile RTL dashboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/ar/dashboard?demo=staff");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.getByRole("link", { name: "الفئات", exact: true }).click();
  await expect(page).toHaveURL(/\/ar\/dashboard\/categories$/);
  await page.getByRole("button", { name: "فئة جديدة", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("الاسم", { exact: true }).fill("تطبيقات الويب");
  await dialog.getByRole("button", { name: "إنشاء", exact: true }).click();
  await expect(page.getByText("تطبيقات الويب", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("public English routes work through a proxy with a different listener port", async ({ request }) => {
  const headers = { Host: "frontend.example.test", "X-Forwarded-Proto": "https" };
  const home = await request.get("/", { headers });
  expect(home.status()).toBe(200);
  expect(await home.text()).toContain('<html lang="en"');

  const redirect = await request.get("/en/reset-password?key=test%3Akey", { headers, maxRedirects: 0 });
  expect(redirect.status()).toBe(308);
  expect(new URL(redirect.headers().location, "https://frontend.example.test").href)
    .toBe("https://frontend.example.test/reset-password?key=test%3Akey");
});
