import { expect } from "@playwright/test";
import {
  ASHA,
  pickUp,
  pressStart,
  ring,
  startCall,
  test,
  UNDERSTOOD,
} from "./line";
import { show, standIn, TALK } from "./livekit";

const alert = '[role="alert"]';

test("opening the page doesn't create a call", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  page.on("websocket", (socket) => asked.push(socket.url()));
  await page.goto("/");
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByRole("button", { name: "Start call" })).toBeVisible();
  expect(asked.filter((url) => url.includes("/api/"))).toEqual([]);
  expect(asked.filter((url) => url.includes("127.0.0.1:9"))).toEqual([]);
});

test("no call starts until the visitor says they understand it's a demo", async ({
  page,
}) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  await page.goto("/");
  const start = page.getByRole("button", { name: "Start call" });
  await expect(start).toHaveAttribute("aria-disabled", "true");
  await start.dispatchEvent("click");
  await expect(page.locator(alert)).toContainText("Tick the box");
  expect(asked.filter((url) => url.includes("/api/"))).toEqual([]);
  await page.getByLabel(UNDERSTOOD).check();
  await expect(page.locator(alert)).toBeHidden();
  await expect(start).toHaveAttribute("aria-disabled", "false");
});

test("the card, the details and the reference appear as they happen", async ({
  page,
}) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);

  await line.lakshmi("card", { card_id: "IB-HORIZON" });
  const card = page.getByRole("region", { name: "India Bharat Horizon" });
  await expect(card).toContainText("₹9,999");
  await expect(card).toContainText("₹12,50,000");
  await expect(card).toContainText("35.88%");

  await line.upToYes("IB-VOYAGER", { ...ASHA, full_name: "Asha Menen" });
  await expect(card).toBeHidden();
  const details = page.getByRole("region", { name: "Your details" });
  await expect(details).toContainText("Asha Menen");
  await expect(details).toContainText("+91 98000 00101");
  await line.lakshmi("details", ASHA);
  await expect(details).toContainText("Asha Menon");
  await expect(page.getByText("APP-0001")).toBeHidden();

  await line.apply("IB-VOYAGER");
  const saved = page.getByRole("region", { name: "Application received" });
  await expect(saved).toContainText("APP-0001");
  await expect(saved).toContainText("within 5 working days");
  await expect(page.locator("body")).not.toContainText(/approved/i);
  await expect(
    page.getByRole("region", { name: "Key Fact Statement" }),
  ).toContainText("₹2,999");
});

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

test("after a call, the page says what happens next", async ({ page }) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.upToYes("IB-HORIZON");
  await line.bookCallback();
  await expect(page.getByText("CB-0001")).toBeVisible();
  await page.getByRole("button", { name: "End call" }).click();
  await expect(
    page.getByRole("heading", { name: "Your call has ended" }),
  ).toBeFocused();
  await expect(
    page.getByRole("region", { name: "Callback booked" }),
  ).toContainText("Tuesday, 12 January 2027, 11:00 AM, India time");
  await expect(page.locator(alert)).toBeHidden();
  await line.end();
  await page.getByRole("button", { name: "Start another call" }).click();
  await expect(
    page.getByRole("heading", { name: "Your call with Lakshmi" }),
  ).toBeFocused();
  await expect(page.getByText("CB-0001")).toBeHidden();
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

test("a busy line says so, in the backend's words", async ({
  page,
  request,
}) => {
  for (let calls = 0; calls < 5; calls++) await ring(request);
  await page.goto("/");
  await pressStart(page);
  await expect(page.locator(alert)).toContainText("lines are busy");
  await expect(page.getByRole("button", { name: "Start call" })).toBeVisible();
});

test("a visitor's twenty-first call in an hour is refused", async ({
  page,
  request,
}) => {
  for (let calls = 0; calls < 20; calls++) await (await ring(request)).end();
  await page.goto("/");
  await pressStart(page);
  await expect(page.locator(alert)).toContainText("20 calls");
});

test("a dropped call says so, and keeps what was saved", async ({ page }) => {
  const livekit = await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.apply("IB-VOYAGER");
  await expect(page.getByText("APP-0001").first()).toBeVisible();
  await livekit.drop();
  await expect(page.locator(alert)).toContainText(
    "The call dropped. Check your internet connection, then start another call.",
  );
  await expect(page.getByText("APP-0001").first()).toBeVisible();
});

test("the visitor is told when a call can't be taken", async ({ page }) => {
  await page.route("/api/calls", (route) => route.fulfill({ status: 503 }));
  await page.goto("/");
  await pressStart(page);
  await expect(page.locator(alert)).toContainText("can't take your call");
});

test("the visitor is told when a call doesn't connect", async ({ page }) => {
  await page.goto("/");
  await pressStart(page);
  await expect(page.locator(alert)).toContainText("didn't connect");
  await expect(page.getByRole("button", { name: "Start call" })).toBeVisible();
});
