import { expect, test } from "@playwright/test";

test("the page says that this is a demo", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByText(
      "Demo only. India Bharat Bank is a made-up bank, not connected to any real bank. Please don't give real personal details.",
    ),
  ).toBeVisible();
});

test("the visitor is told when a call can't be taken", async ({ page }) => {
  await page.route("/api/calls", (route) => route.fulfill({ status: 503 }));
  await page.goto("/");
  await page.getByRole("button", { name: "Start call" }).click();
  await expect(page.getByRole("alert")).toContainText("can't take your call");
});

test("the visitor is told when a call doesn't connect", async ({ page }) => {
  await page.route("/api/calls", (route) =>
    route.fulfill({
      json: {
        call_id: "1",
        server_url: "ws://127.0.0.1:9",
        participant_token: "not-a-token",
      },
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Start call" }).click();
  await expect(page.getByRole("alert")).toContainText("didn't connect");
  await expect(page.getByRole("button", { name: "Start call" })).toBeVisible();
});
