import { expect } from "@playwright/test";
import { test } from "./line";

test.use({
  launchOptions: { args: ["--use-fake-ui-for-media-stream=deny"] },
});

test("a blocked microphone says how to allow it, and no call is made", async ({
  page,
}) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  await page.goto("/");
  await page.getByRole("button", { name: "Start call" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "allow it in your browser's settings",
  );
  expect(asked.filter((url) => url.includes("/api/"))).toEqual([]);
});
