import { expect, test } from "@playwright/test";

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
