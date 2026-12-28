const { test, expect } = require("@playwright/test");

test.describe("SupPFE E2E", () => {
  test("RBAC menus par rôle et absence d'erreur console", async ({ page }) => {
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));

    await page.goto("/");
    await page.click('[data-email="etudiant1@isi-suptech.edu"]');
    await page.click('#login-form button[type="submit"]');

    await expect(page.locator("#app-view")).toBeVisible();
    await expect(page.locator("#nav-staff")).toBeHidden();
    await expect(page.locator("#nav-settings")).toBeHidden();

    await page.click("#logout-btn");
    await page.click('[data-email="admin@isi-suptech.edu"]');
    await page.click('#login-form button[type="submit"]');

    await expect(page.locator("#nav-staff")).toBeVisible();
    await expect(page.locator("#nav-students")).toBeVisible();
    await expect(page.locator("#nav-settings")).toBeVisible();
    expect(errors).toEqual([]);
  });

  test("Protection XSS sur création de sujet", async ({ page }) => {
    let dialogTriggered = false;
    page.on("dialog", async (d) => {
      dialogTriggered = true;
      await d.dismiss();
    });

    await page.goto("/");
    await page.click('[data-email="admin@isi-suptech.edu"]');
    await page.click('#login-form button[type="submit"]');
    await page.click('[data-tab="topics"]');
    await page.click("#open-topic-modal");
    await page.fill("#topic-title", '<img src=x onerror=alert(1)> Sujet XSS');
    await page.fill("#topic-desc", "Test échappement HTML");
    await page.click('#topic-form button[type="submit"]');

    await expect(page.locator("#topics-list")).toContainText("<img src=x onerror=alert(1)>");
    expect(dialogTriggered).toBe(false);
  });
});
