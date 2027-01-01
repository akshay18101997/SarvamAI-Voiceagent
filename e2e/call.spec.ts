import { expect } from "@playwright/test";
import {
  ASHA,
  ONLY_SAYS_NO,
  pickUp,
  pressStart,
  ring,
  startCall,
  test,
  UNDERSTOOD,
} from "./line";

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

test("the two cards stay after a check says no, and after the call", async ({
  page,
}) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.lakshmi("value", {
    supermarkets: 0,
    school_and_bills: 0,
    other_in_india: 20_000,
    abroad_each_time: 100_000,
    times_abroad_a_year: 12,
    currency_abroad: "INR",
  });
  const year = page.getByRole("region", { name: "Your year with each card" });
  await expect(year).toContainText("India Bharat Horizon");
  await expect(year).not.toContainText("You can't have");

  await line.lakshmi("card", { card_id: "IB-HORIZON" });
  await line.lakshmi("eligibility", ONLY_SAYS_NO);
  const note =
    "You can't have India Bharat Horizon or India Bharat Voyager at the moment.";
  await expect(year).toContainText(note);

  await line.end("question_answered");
  await page.getByRole("button", { name: "End call" }).click();
  await expect(page.getByText("Your call has ended")).toBeVisible();
  await expect(year).toContainText(note);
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

test("a call that breaks down says it's the bank's problem", async ({
  page,
}) => {
  const livekit = await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  await expect(page.getByText("Connecting")).toBeVisible();
  await line.end("broke_down");
  await livekit.drop();
  await expect(page.locator(alert)).toContainText(
    "Lakshmi isn't available right now. The problem is on our side",
  );
  await expect(page.locator(alert)).not.toContainText("internet connection");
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
