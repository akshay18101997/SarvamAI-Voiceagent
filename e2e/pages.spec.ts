import { AxeBuilder } from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import {
  DEMO,
  ONLY_SAYS_NO,
  openDesk,
  pickUp,
  ring,
  startCall,
  test,
} from "./line";
import { show, standIn, TALK } from "./livekit";

/** Really worth 36,000 rupees. */
const WRONG = "Voyager's 24 lakh miles are worth about 24,000 rupees.";

/** A call in full swing, with a card on the screen. */
async function talk(page: Page) {
  await pickUp(page);
  await standIn(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.lakshmi("card", { card_id: "IB-VOYAGER" });
  await expect(page.getByText("₹2,999")).toBeVisible();
  return line;
}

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
  "3-call-listening": async (page) => {
    await talk(page);
    await expect(page.getByRole("status")).toHaveText("Listening");
  },
  "3-call-thinking": async (page) => {
    await talk(page);
    await show(page, "thinking", [
      ...TALK,
      ["You", "What does it cost if I don't pay in full?"],
    ]);
    await expect(page.getByRole("status")).toHaveText("Thinking");
  },
  "3-call-speaking": async (page) => {
    await (await talk(page)).upToYes("IB-VOYAGER");
    await show(page, "speaking", [
      ...TALK,
      ["You", "It's Asha Menon, 98000 00101."],
      [
        "Lakshmi",
        "I have Asha Menon, on 98000 00101, and asha.menon@example.com. Is that right?",
      ],
    ]);
    await expect(page.getByText("asha.menon@example.com")).toHaveCount(2);
    await expect(page.getByRole("status")).toHaveText("Lakshmi is speaking");
  },
  "3-call-comparing": async (page) => {
    const line = await talk(page);
    await line.lakshmi("value", {
      supermarkets: 10_000,
      school_and_bills: 0,
      other_in_india: 30_000,
      abroad_each_time: 72_000,
      times_abroad_a_year: 12,
      currency_abroad: "INR",
    });
    const year = page.getByRole("region", { name: "Your year with each card" });
    await expect(year.getByRole("row").last()).toHaveText(
      "What’s left₹34,387₹9,191",
    );
  },
  "3-call-typing": async (page) => {
    await (await talk(page)).lakshmi("key-facts", { card_id: "IB-VOYAGER" });
    await page.getByRole("button", { name: "Type them yourself" }).click();
    await page.getByLabel("Full name").fill("Asha Menon");
    await page.getByRole("button", { name: "Send to Lakshmi" }).click();
    await expect(page.getByLabel("Mobile")).toHaveAccessibleDescription(
      /ten digits/,
    );
  },
  "4-call-saved": async (page) => {
    await (await talk(page)).apply("IB-VOYAGER");
    await expect(page.getByText("APP-0001").first()).toBeVisible();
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
  "5-ended-comparing": async (page) => {
    const line = await talk(page);
    await line.lakshmi("value", {
      supermarkets: 0,
      school_and_bills: 0,
      other_in_india: 20_000,
      abroad_each_time: 100_000,
      times_abroad_a_year: 5,
      currency_abroad: "INR",
    });
    await line.lakshmi("card", { card_id: "IB-HORIZON" });
    await line.lakshmi("eligibility", ONLY_SAYS_NO);
    await line.end("question_answered");
    await page.getByRole("button", { name: "End call" }).click();
    await expect(page.getByText("Your call has ended")).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Your year with each card" }),
    ).toContainText("You can't have India Bharat Horizon or");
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
    await line.says("lakshmi", WRONG);
    await line.end();
    await ring(page.request);
    await openDesk(page);
    await expect(page.getByText("Check figures")).toBeVisible();
  },
  "9-one-call": async (page) => {
    const line = await ring(page.request);
    await line.lakshmi("start");
    await line.apply("IB-VOYAGER");
    await line.says("lakshmi", WRONG);
    await line.end();
    await openDesk(page, `/#/desk/calls/${line.callId}`);
    await expect(
      page.getByRole("region", { name: "Figures to check" }),
    ).toContainText(WRONG);
  },
  "10-instructions": async (page) => {
    await openDesk(page, "/#/desk/instructions");
    await expect(page.getByText("You are Lakshmi")).toBeVisible();
  },
};

for (const [name, open] of Object.entries(PAGES))
  test(`${name} fits a phone and a computer, says it's a demo and is accessible`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page);
    const title = await page.getByRole("heading", { level: 1 }).innerText();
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
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations).toEqual([]);
        await page.screenshot({
          path: `e2e/screenshots/${name}-${String(width)}-${colorScheme}.png`,
          fullPage: true,
        });
        // A pretend call can drop, and then these would be checks of another page.
        await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      }
    }
  });
