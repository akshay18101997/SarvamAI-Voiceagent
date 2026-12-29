import { expect, type Page } from "@playwright/test";
import { DEMO, openDesk, pickUp, ring, startCall, test } from "./line";

const PAGES: Record<string, (page: Page) => Promise<void>> = {
  "1-start": async (page) => {
    await page.goto("/");
  },
  "2-call-begins": async (page) => {
    await pickUp(page);
    await page.goto("/");
    await startCall(page);
    await expect(page.getByText("When Lakshmi recommends")).toBeVisible();
  },
  "4-call-saved": async (page) => {
    await pickUp(page);
    await page.goto("/");
    await (await startCall(page)).apply("IB-VOYAGER");
    await expect(page.getByText("APP-0001").first()).toBeVisible();
  },
  "3-call-details": async (page) => {
    await pickUp(page);
    await page.goto("/");
    const line = await startCall(page);
    await line.upToYes("IB-VOYAGER");
    await expect(page.getByText("asha.menon@example.com")).toBeVisible();
  },
  "5-ended": async (page) => {
    await pickUp(page);
    await page.goto("/");
    const line = await startCall(page);
    await line.apply("IB-HORIZON");
    await line.bookCallback();
    await expect(page.getByText("CB-0001")).toBeVisible();
    await page.getByRole("button", { name: "End call" }).click();
    await expect(page.getByText("Your call has ended")).toBeVisible();
  },
  "6-passcode": async (page) => {
    await page.goto("/#/desk");
  },
  "7-no-calls": async (page) => {
    await openDesk(page);
    await expect(page.getByText("no calls yet")).toBeVisible();
  },
  "8-calls": async (page) => {
    const line = await ring(page.request);
    await line.lakshmi("start");
    await line.apply("IB-FAMILY");
    await line.bookCallback();
    await line.end();
    await ring(page.request);
    await openDesk(page);
    await expect(page.getByRole("table")).toBeVisible();
  },
  "9-one-call": async (page) => {
    const line = await ring(page.request);
    await line.lakshmi("start");
    await line.apply("IB-VOYAGER");
    await line.end();
    await openDesk(page, `/#/desk/calls/${line.callId}`);
    await expect(page.getByText("Conversation")).toBeVisible();
  },
  "10-instructions": async (page) => {
    await openDesk(page, "/#/desk/instructions");
    await expect(page.getByText("You are Lakshmi")).toBeVisible();
  },
};

for (const [name, open] of Object.entries(PAGES))
  test(`${name} fits a phone and a computer, and says it's a demo`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page);
    for (const [width, height] of [
      [390, 844],
      [1280, 800],
    ] as const) {
      await page.setViewportSize({ width, height });
      await expect(page.getByText(DEMO)).toBeInViewport({ ratio: 1 });
      const across = await page.evaluate(
        () => document.documentElement.scrollWidth,
      );
      expect(across).toBeLessThanOrEqual(width);
      for (const colorScheme of ["light", "dark"] as const) {
        await page.emulateMedia({ colorScheme });
        await page.screenshot({
          path: `e2e/screenshots/${name}-${String(width)}-${colorScheme}.png`,
          fullPage: true,
        });
      }
    }
  });
