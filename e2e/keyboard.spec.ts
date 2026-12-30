import { expect, type Page } from "@playwright/test";
import {
  ASHA,
  openDesk,
  PASSCODE,
  pickUp,
  ring,
  startCall,
  test,
  UNDERSTOOD,
} from "./line";
import { standIn } from "./livekit";

/** Press Tab until something has the focus, as someone without a mouse would. */
async function tabTo(
  page: Page,
  role: "button" | "checkbox" | "link",
  name: string,
) {
  const target = page.getByRole(role, { name });
  await expect(async () => {
    await page.keyboard.press("Tab");
    await expect(target).toBeFocused({ timeout: 50 });
  }).toPass({ intervals: [0], timeout: 5000 });
  const outline = await target.evaluate((it) => getComputedStyle(it).outline);
  expect(outline).toContain("3px");
}

const heading = (page: Page, name: string | RegExp) =>
  page.getByRole("heading", { level: 1, name });

test("a whole call can be made with only a keyboard", async ({ page }) => {
  await pickUp(page);
  await page.goto("/");
  await tabTo(page, "checkbox", UNDERSTOOD);
  await page.keyboard.press("Space");
  await tabTo(page, "button", "Start call");
  const created = page.waitForResponse("/api/calls");
  await page.keyboard.press("Enter");
  await created;
  await expect(heading(page, "Your call with Lakshmi")).toBeFocused();
  await expect(page.getByRole("status")).toHaveText("Connecting");
  await tabTo(page, "button", "End call");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Start call" })).toBeVisible();
});

test("what's left after a call works with only a keyboard", async ({
  page,
}) => {
  await pickUp(page);
  await page.addInitScript(() => {
    window.print = () => {
      document.title = "Printed";
    };
  });
  await page.goto("/");
  const line = await startCall(page);
  await line.apply("IB-VOYAGER");
  await expect(page.getByText("APP-0001").first()).toBeVisible();
  await tabTo(page, "button", "Print this page");
  await page.keyboard.press("Enter");
  await expect(page).toHaveTitle("Printed");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("button", { name: "End call" })).toBeFocused();
  await page.keyboard.press("Space");
  await expect(heading(page, "Your call has ended")).toBeFocused();
  await line.end();
  await tabTo(page, "button", "Start another call");
  await page.keyboard.press("Enter");
  await expect(heading(page, "Your call with Lakshmi")).toBeFocused();
});

test("details can be typed with only a keyboard", async ({ page }) => {
  await pickUp(page);
  await standIn(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.lakshmi("key-facts", { card_id: "IB-VOYAGER" });
  await tabTo(page, "button", "Type them yourself");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Full name")).toBeFocused();
  await page.keyboard.type(ASHA.full_name);
  await page.keyboard.press("Tab");
  await page.keyboard.type(ASHA.mobile);
  await page.keyboard.press("Tab");
  await page.keyboard.type(ASHA.email);
  await tabTo(page, "button", "Send to Lakshmi");
  await page.keyboard.press("Enter");
  await expect(page.getByText(ASHA.email)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Type them yourself" }),
  ).toBeFocused();
});

test("the team's pages work with only a keyboard", async ({
  page,
  request,
}) => {
  const line = await ring(request);
  await line.lakshmi("start");
  await line.apply("IB-VOYAGER");
  await line.end();
  await page.goto("/#/desk");
  await expect(heading(page, "The cards team")).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.type("a guess");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText("isn't the team's");
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type(PASSCODE);
  await tabTo(page, "button", "Open");
  await page.keyboard.press("Enter");
  await expect(heading(page, "Calls")).toBeFocused();
  await tabTo(page, "button", "Refresh");
  await page.keyboard.press("Enter");
  await tabTo(page, "link", "Open file");
  await page.keyboard.press("Enter");
  await expect(heading(page, /11 January 2027/)).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(heading(page, "Lakshmi’s instructions")).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(heading(page, "Calls")).toBeFocused();
});

test("the conversation scrolls with the keyboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await pickUp(page);
  await standIn(page);
  await page.goto("/");
  await startCall(page);
  const first = page.getByText("Hello, I'm Lakshmi");
  await expect(first).not.toBeInViewport();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("region", { name: "Conversation" }),
  ).toBeFocused();
  await page.keyboard.press("Home");
  await expect(first).toBeInViewport();
  await page.keyboard.press("End");
  await expect(first).not.toBeInViewport();
});

test("long pages scroll with the keyboard", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openDesk(page, "/#/desk/instructions");
  await expect(page.getByText("You are Lakshmi")).toBeVisible();
  await page.keyboard.press("End");
  await expect
    .poll(() => page.evaluate(() => window.scrollY))
    .toBeGreaterThan(500);
});
