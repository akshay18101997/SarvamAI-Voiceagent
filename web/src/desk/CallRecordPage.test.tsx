import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { at, EMPTY, open, RECORD, stubDesk } from "./deskForTests";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows a call in full", async () => {
  stubDesk({ calls: [], "calls/1": RECORD });
  open("#/desk/calls/1");
  await screen.findByText("Conversation");
  const page = screen.getByRole("main").textContent;
  for (const shown of [
    "Median 2.0 s, slowest 2.5 s",
    "Length5:00",
    "Self employed for 26 months",
    "₹1,25,000",
    "India Bharat VoyagerLikely",
    "India Bharat HorizonNot at the moment. Income is too low.",
    "India Bharat Voyager at 10:03 AM",
    "“yes, please go ahead”",
    "Tuesday, 12 January 2027, 11:00 AM",
    "Customer 10:01 AMHi",
    "replied in 1.5 s",
  ])
    expect(page).toContain(shown);
});

it("copies a conversation without the customer's details", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  stubDesk({ calls: [], "calls/1": RECORD });
  open("#/desk/calls/1");
  fireEvent.click(await screen.findByText("Copy conversation"));
  expect(await screen.findByText("Copied.")).toBeTruthy();
  expect(writeText).toHaveBeenCalledWith(
    `Monday, 11 January 2027, 10:00 AM. Application received

Lakshmi 10:00 AM
Hello

Customer 10:01 AM
Hi, I'm [hidden]

Lakshmi 10:02 AM, replied in 1.5 s
One

Lakshmi 10:03 AM, replied in 2.5 s
Two`,
  );
  writeText.mockRejectedValue(new DOMException("not allowed"));
  fireEvent.click(screen.getByText("Copy conversation"));
  await waitFor(() => {
    expect(screen.getByRole("status").textContent).toContain(
      "nothing was copied",
    );
  });
});

it("offers no copy of a call whose details can't be hidden yet", async () => {
  const going = { ...RECORD, words_to_copy: null, status: "in_progress" };
  stubDesk({ calls: [], "calls/1": { ...going, ended_at: null } });
  open("#/desk/calls/1");
  await screen.findByText("Conversation");
  expect(screen.queryByText("Copy conversation")).toBeNull();
});

it("shows a call where nothing happened", async () => {
  stubDesk({ calls: [], "calls/1": { ...RECORD, ...EMPTY } });
  open("#/desk/calls/1");
  expect(
    await screen.findByText(
      /ended before Lakshmi or the customer said anything/,
    ),
  ).toBeTruthy();
  expect(screen.getByText("There was no check on this call.")).toBeTruthy();
  expect(screen.getByText("None measured")).toBeTruthy();
});

it.each([
  [null, null, "Not asked"],
  ["salaried" as const, null, "Employed"],
  ["salaried" as const, 2, "Employed for 2 months"],
])(
  "shows what wasn't asked, once an answer ruled out every card",
  async (employment, months_in_work, work) => {
    const customer = {
      age: 27,
      lives_in_india: true,
      has_pan_and_aadhaar: false,
      employment,
      months_in_work,
      monthly_income: null,
      monthly_debt_payments: null,
    };
    const check = { customer, result: [], checked_at: at(2) };
    stubDesk({
      calls: [],
      "calls/1": { ...RECORD, eligibility_checks: [check] },
    });
    open("#/desk/calls/1");
    const answer = async (question: string) =>
      (await screen.findByText(question)).nextElementSibling?.textContent;
    expect(await answer("Has a PAN and an Aadhaar")).toBe("No");
    expect(await answer("Work")).toBe(work);
    expect(await answer("Monthly income")).toBe("Not asked");
  },
);

it("doesn't say a call has ended while it's still going", async () => {
  const going = { ...RECORD, ...EMPTY, status: "in_progress", ended_at: null };
  stubDesk({ calls: [], "calls/1": going });
  open("#/desk/calls/1");
  expect(await screen.findByText("Nothing has been said yet.")).toBeTruthy();
});

it("says so when a call isn't there", async () => {
  stubDesk({ calls: [] });
  open("#/desk/calls/none");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "There's no call here",
  );
});
