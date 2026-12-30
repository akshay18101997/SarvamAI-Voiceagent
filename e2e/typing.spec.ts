import { expect, type Page } from "@playwright/test";
import { ASHA, pickUp, startCall, test } from "./line";
import { show, standIn, TALK, told } from "./livekit";

/** Start a call that has got as far as the key facts. */
async function afterKeyFacts(page: Page) {
  await pickUp(page);
  await standIn(page);
  await page.goto("/");
  const line = await startCall(page);
  await line.lakshmi("card", { card_id: "IB-VOYAGER" });
  await expect(page.getByText("₹2,999")).toBeVisible();
  await expect(page.getByText("Type them yourself")).toBeHidden();
  await line.lakshmi("key-facts", { card_id: "IB-VOYAGER" });
  return line;
}

test("a customer can type their details, and fix a mistake", async ({
  page,
}) => {
  const line = await afterKeyFacts(page);
  await page.getByRole("button", { name: "Type them yourself" }).click();
  await page.getByLabel("Full name").fill(ASHA.full_name);
  await page.getByLabel("Mobile").fill("12345");
  await page.getByLabel("Email").fill(ASHA.email);
  await page.getByRole("button", { name: "Send to Lakshmi" }).click();
  const mobile = page.getByLabel("Mobile");
  await expect(mobile).toHaveAccessibleDescription(/ten digits/);
  await expect(mobile).toBeFocused();
  await expect(mobile).toHaveValue("12345");
  await expect(page.getByLabel("Email")).toHaveValue(ASHA.email);

  await mobile.fill(ASHA.mobile);
  await page.getByRole("button", { name: "Send to Lakshmi" }).click();
  await expect(mobile).toBeHidden();
  const details = page.getByRole("region", { name: "Your details" });
  await expect(details).toContainText("+91 98000 00101");
  await expect(details).toContainText(ASHA.email);
  expect(await told(page)).toEqual([
    { destinationIdentity: "Lakshmi", method: "typing", payload: "" },
    { destinationIdentity: "Lakshmi", method: "details_typed", payload: "" },
  ]);

  await line.apply("IB-VOYAGER");
  await expect(page.getByText("APP-0001").first()).toBeVisible();
  await expect(page.getByText("Type them yourself")).toBeHidden();
});

test("the form closes once an application is saved", async ({ page }) => {
  const line = await afterKeyFacts(page);
  await page.getByRole("button", { name: "Type them yourself" }).click();
  await expect(page.getByLabel("Full name")).toBeVisible();
  await line.apply("IB-VOYAGER");
  await expect(page.getByLabel("Full name")).toBeHidden();
});

test("the call goes on while someone types", async ({ page }) => {
  await afterKeyFacts(page);
  await page.getByRole("button", { name: "Type them yourself" }).click();
  const name = page.getByLabel("Full name");
  await name.pressSequentially("Asha");
  await show(page, "speaking", [...TALK, ["Lakshmi", "Take your time."]]);
  await expect(page.getByText("Take your time.")).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Lakshmi is speaking");
  await name.pressSequentially(" Menon");
  await expect(name).toBeFocused();
  await expect(name).toHaveValue("Asha Menon");
});
