import { expect } from "@playwright/test";
import {
  ASHA,
  openDesk,
  PASSCODE,
  pickUp,
  ring,
  startCall,
  test,
} from "./line";

const HOSTILE = "<img src=x onerror=\"document.title='broken'\"><b>Asha</b>";

test("the team's pages open only with the passcode", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  await page.goto("/#/desk");
  await expect(page.getByRole("table")).toBeHidden();
  await page.getByLabel("Passcode").fill("a guess");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "That isn't the team's passcode",
  );
  await page.getByLabel("Passcode").fill(PASSCODE);
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByText("There are no calls yet")).toBeVisible();

  expect(asked.filter((url) => url.includes(PASSCODE))).toEqual([]);
  expect(page.url()).not.toContain(PASSCODE);
  const kept = await page.evaluate(() =>
    JSON.stringify([localStorage, sessionStorage, document.cookie]),
  );
  expect(kept).toBe('[{},{},""]');
  await page.reload();
  await expect(page.getByLabel("Passcode")).toHaveValue("");
});

test("the list shows every call, newest first", async ({ page, request }) => {
  const first = await ring(request);
  await first.lakshmi("start");
  await first.lakshmi("card", { card_id: "IB-FAMILY" });
  await first.end("not_interested");
  const second = await ring(request);
  await second.lakshmi("start");
  await second.apply("IB-VOYAGER");
  await second.end();
  await openDesk(page);
  const cells = page.getByRole("row").nth(1).getByRole("cell");
  await expect(cells).toHaveText([
    "11 Jan, 10:00 AM",
    "Application received",
    "India Bharat Voyager",
    "APP-0001",
    "0:00",
    "Open file",
  ]);
  await expect(page.getByRole("row").nth(2)).toContainText("Not interested");

  await ring(request);
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByRole("row").nth(1)).toContainText("Waiting");
  await page.getByRole("row").nth(2).getByText("Open file").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Monday, 11 January 2027, 10:00 AM",
  );
  await expect(
    page.getByRole("region", { name: "Application received" }),
  ).toContainText("APP-0001");
});

test("a conversation is copied without the customer's details", async ({
  page,
  request,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const line = await ring(request);
  await line.lakshmi("start");
  await line.apply("IB-VOYAGER");
  await line.end();
  await openDesk(page, `/#/desk/calls/${line.callId}`);
  await expect(page.getByText(ASHA.email).last()).toBeVisible();
  await page.getByRole("button", { name: "Copy conversation" }).click();
  await expect(page.getByRole("status")).toHaveText("Copied.");
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toContain("Yes, please go ahead.");
  expect(copied).toContain("[hidden]");
  for (const detail of ["Asha", "Menon", "98000", "00101", "example.com"])
    expect(copied).not.toContain(detail);
});

test("a call shows everything that was said and saved", async ({
  page,
  request,
}) => {
  const line = await ring(request);
  await line.lakshmi("start");
  await line.apply("IB-VOYAGER");
  await line.bookCallback();
  await line.says("lakshmi", "Your reference is on the screen.", 3);
  await line.end();
  await openDesk(page, `/#/desk/calls/${line.callId}`);
  const region = (name: string) => page.getByRole("region", { name });
  await expect(region("Conversation")).toContainText("Yes, please go ahead.");
  await expect(region("Conversation")).toContainText("replied in 3.0 s");
  await expect(page.getByText("Median 2.5 s, slowest 3.0 s")).toBeVisible();
  await expect(region("Eligibility check")).toContainText("₹2,00,000");
  await expect(region("Eligibility check")).toContainText("Likely");
  await expect(region("Application received")).toContainText("APP-0001");
  await expect(region("Application received")).toContainText(
    "“yes, please go ahead”",
  );
  await expect(region("Callback booked")).toContainText("CB-0001");
  await expect(region("Callback booked")).toContainText(
    "“yes, please go ahead”",
  );
});

test("code in what a customer says shows as plain text", async ({
  page,
  context,
}) => {
  await pickUp(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.apply("IB-VOYAGER", { ...ASHA, full_name: HOSTILE });
  await line.says("caller", HOSTILE);
  await expect(
    page.getByRole("region", { name: "Application received" }),
  ).toContainText(HOSTILE);

  const desk = await context.newPage();
  await openDesk(desk, `/#/desk/calls/${line.callId}`);
  await expect(
    desk.getByRole("region", { name: "Conversation" }).getByText(HOSTILE, {
      exact: true,
    }),
  ).toBeVisible();
  for (const opened of [page, desk]) {
    await expect(opened.locator("img")).toHaveCount(0);
    await expect(opened).not.toHaveTitle("broken");
  }
});

test("the instructions can be read but not changed", async ({ page }) => {
  await openDesk(page, "/#/desk/instructions");
  await expect(page.getByText("You are Lakshmi")).toBeVisible();
  await expect(
    page.locator("input, textarea, select, button, [contenteditable]"),
  ).toHaveCount(0);
});

test("a call that isn't there says so", async ({ page }) => {
  await openDesk(page, "/#/desk/calls/none");
  await expect(page.getByRole("alert")).toContainText("There's no call here");
});
