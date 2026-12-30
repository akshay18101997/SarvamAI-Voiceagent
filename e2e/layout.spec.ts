import { expect } from "@playwright/test";
import { pickUp, startCall, test } from "./line";
import { show, standIn, TALK } from "./livekit";

test("the fee, the interest and the rewards are the same size", async ({
  page,
}) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  for (const [name, show] of [
    ["India Bharat Family", () => line.upToYes("IB-FAMILY")],
    ["Key Fact Statement", () => line.apply("IB-FAMILY")],
  ] as const) {
    await show();
    const figures = page.getByRole("region", { name }).locator(".figure");
    await expect(figures).toHaveText(["₹999", "45%", "5%", "3%", "0.5%"]);
    const sizes = await figures.evaluateAll((all) =>
      all.map((figure) => {
        const { fontSize, fontWeight, color } = getComputedStyle(figure);
        return `${fontSize} ${fontWeight} ${color}`;
      }),
    );
    expect(new Set(sizes).size).toBe(1);
  }
});

test("the page keeps its shape from the start of a call to the end", async ({
  page,
}) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  const button = page.getByRole("button", { name: "End call" });
  const beside = page.locator(".beside");
  const place = await button.boundingBox();
  const width = await beside.evaluate((side) => side.clientWidth);
  const looksTheSame = async () => {
    expect(await button.boundingBox()).toEqual(place);
    expect(await beside.evaluate((side) => side.clientWidth)).toBe(width);
  };
  await expect(beside).toContainText("When Lakshmi recommends a card");

  await line.upToYes("IB-VOYAGER");
  await expect(beside).toContainText("Your details");
  await expect(beside).toContainText("₹2,999");
  await looksTheSame();

  await line.apply("IB-VOYAGER");
  await expect(beside).toContainText("APP-0001");
  await looksTheSame();
  await expect(page.getByText("Tell Lakshmi")).toBeHidden();
  await expect(page.getByText("₹2,999")).toHaveCount(1);
});

test("on a phone, the conversation and a card's costs fit on one screen", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await pickUp(page);
  await standIn(page);
  await page.goto("/");
  const line = await startCall(page);
  const card = page.getByRole("region", { name: "India Bharat Family" });
  const inView = async () => {
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
    for (const shown of [
      page.getByRole("status"),
      page.getByRole("button", { name: "End call" }),
      page.locator(".lines li").last(),
      card.getByRole("heading"),
      card.getByText("Annual fee", { exact: true }),
      card.getByText("₹999", { exact: true }),
      card.getByText("Yearly interest"),
      card.getByText("45%"),
    ])
      await expect(shown).toBeInViewport({ ratio: 1 });
  };
  await line.lakshmi("card", { card_id: "IB-FAMILY" });
  await expect(card).toBeVisible();
  await inView();

  await line.upToYes("IB-FAMILY");
  await show(page, "listening", [...TALK, ["You", "Yes, please go ahead."]]);
  await expect(page.getByText("asha.menon@example.com")).toBeInViewport();
  await expect(page.getByText("Yes, please go ahead.")).toBeVisible();
  await inView();
});

test("the latest line stays in view", async ({ page }) => {
  await pickUp(page);
  await page.goto("/");
  await startCall(page);
  const lines = page.getByRole("list", { name: "What you've both said" });
  await lines.evaluate((list) => {
    for (let line = 1; line <= 60; line++) {
      const item = document.createElement("li");
      item.textContent = `Line ${String(line)}`;
      list.append(item);
    }
  });
  await expect(lines.getByText("Line 60")).toBeInViewport({ ratio: 1 });
  await expect(lines.getByText("Line 1", { exact: true })).not.toBeInViewport();
});

test("the Key Fact Statement for every card prints on one A4 page", async ({
  page,
}) => {
  await pickUp(page);
  for (const card of ["EVERYDAY", "FAMILY", "VOYAGER", "HORIZON", "STEADY"]) {
    await page.goto("/");
    const line = await startCall(page);
    await line.apply(`IB-${card}`);
    await expect(page.getByText(/^APP-/).first()).toBeVisible();
    await line.end();
    const printed = await page.pdf({
      path: `e2e/screenshots/key-facts-${card.toLowerCase()}.pdf`,
      preferCSSPageSize: true,
    });
    const text = printed.toString("latin1");
    expect(text.match(/\/Type\s*\/Page\b/g)).toHaveLength(1);
    expect(text).toMatch(/\/MediaBox\s*\[0 0 59[45][.\d]* 84[12][.\d]*\]/);
  }
});
