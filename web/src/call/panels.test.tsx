import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { expect, it, vi } from "vitest";
import cards from "../../../data/cards.json";
import {
  callback,
  comparison,
  horizon,
  region,
  saved,
  startCall,
} from "../../testing/call";
import { App } from "../App";

it("shows the card's costs from the records, with GST", async () => {
  await startCall({ card: horizon });
  const { textContent } = await region("India Bharat Horizon");
  expect(textContent).toContain("Annual fee₹9,999plus 18% GST");
  expect(textContent).toContain("Yearly interest35.88%plus 18% GST");
  expect(textContent).toContain("2.99% a month");
  expect(textContent).toContain("₹12,50,000");
  expect(textContent).toContain("1.5 milesfor every ₹1");
});

it.each([
  ["IB-EVERYDAY", ["3.75% a month", "There's no annual fee", "₹1,000 a month"]],
  ["IB-FAMILY", ["₹1,80,000", "₹15,000 or more", "everything earns 0.5%"]],
  ["IB-STEADY", ["RewardsNone", "costs 3% of it", "for 6 months"]],
])("explains the terms of %s", async (id, terms) => {
  await startCall({ card: cards.find(({ card_id }) => card_id === id) });
  const { textContent } = await region(/India Bharat/);
  for (const term of terms) expect(textContent).toContain(term);
});

it("shows two cards side by side, with every fee and what's left", async () => {
  await startCall({ card: horizon, comparison });
  const year = await region("Your year with each card");
  const rows = within(year)
    .getAllByRole("row")
    .map(({ textContent }) => textContent);
  expect(rows).toEqual([
    "India Bharat HorizonIndia Bharat Voyager",
    "Earns₹49,680₹33,120",
    "Annual feeWaived-₹3,539",
    "Foreign currency fee-₹15,293-₹20,390",
    "What’s left₹34,387₹9,191",
  ]);
  for (const fact of [
    "estimates for a year of spending ₹13,44,000, ₹8,64,000 of it abroad",
    "if you pay every bill in full",
    "Fees include 18% GST",
    "Miles are only worth this on travel booked with us",
    "1 US Dollar was ₹90 on 11 January 2027",
  ])
    expect(year.textContent).toContain(fact);
});

it("leaves out what doesn't matter to someone who spends only in India", async () => {
  const cards = comparison.cards.map((card) => ({
    ...card,
    miles: 0,
    fee_abroad: 0,
  }));
  await startCall({
    comparison: { ...comparison, spent_abroad: 0, rate_from: null, cards },
  });
  const { textContent } = await region("Your year with each card");
  expect(textContent).not.toMatch(/Foreign|abroad|Miles|US Dollar/);
});

it("keeps the two cards after a check, and says which aren't available", async () => {
  await startCall({ comparison });
  const year = await region("Your year with each card");
  expect(year.textContent).not.toContain("You can't have");
  cleanup();
  const not_available = comparison.cards.map(({ name }) => name);
  await startCall({ comparison: { ...comparison, not_available } });
  const { textContent } = await region("Your year with each card");
  expect(textContent).toContain(
    "You can't have India Bharat Horizon or India Bharat Voyager at the moment.",
  );
  expect(textContent).toContain("₹34,387");
});

it("puts the sums away once there's an application", async () => {
  await startCall({ ...saved, comparison });
  await region("Application received");
  expect(screen.queryByText("Your year with each card")).toBeNull();
});

it("shows the details until they're saved", async () => {
  await startCall({ details: saved.details, can_type_details: true });
  const { textContent } = await region("Your details");
  expect(textContent).toContain("Asha Menon");
  expect(textContent).toContain("+91 98000 00101");
  expect(textContent).toContain("Is something wrong? Tell Lakshmi.");
});

it("shows the details for a callback, which have no email", async () => {
  const details = { ...saved.details, email: null };
  await startCall({ details, can_type_details: true });
  const { textContent } = await region("Your details");
  expect(textContent).toContain("+91 98000 00101");
  expect(textContent).not.toContain("Email");
});

it("has something beside the conversation from the start", async () => {
  await startCall();
  expect(screen.getByText(/When Lakshmi recommends a card/)).toBeTruthy();
});

it("shows the reference and the Key Fact Statement", async () => {
  await startCall({ ...saved, callback });
  const received = (await region("Application received")).textContent;
  expect(received).toContain("APP-0001");
  expect(received).toContain("asha.menon@example.com");
  expect(received).toContain("within 5 working days");
  expect(received).not.toMatch(/approved/i);
  expect((await region("Callback booked")).textContent).toContain(
    "Tuesday, 12 January 2027, 11:00 AM, India time. This is a demo, so nobody will contact you.",
  );
  const facts = (await region(/Key Fact Statement/)).textContent;
  for (const fact of ["₹9,999", "35.88%", "₹750", "₹29.90", "7 working days"])
    expect(facts).toContain(fact);
  for (const fact of [
    "Interest starts the same day, at 35.88% a year.",
    "They expire 3 years after you earn them.",
    "2,00,000 miles after spending ₹1,25,000 in the first 90 days.",
    "Write to cards@indiabharatbank.example",
  ])
    expect(facts).toContain(fact);
});

it("says that nobody will be in touch wherever it mentions a call or a link", async () => {
  const nobody = "This is a demo, so nobody will contact you.";
  render(<App />);
  expect(
    screen.getByText(/booking a call from a person/).textContent,
  ).toContain(nobody);
  cleanup();
  await startCall({ ...saved, callback });
  for (const name of [
    "Application received",
    "Callback booked",
    /Key Fact Statement/,
  ])
    expect((await region(name)).textContent).toContain(nobody);
});

it("prints the Key Fact Statement", async () => {
  const print = vi.fn();
  vi.stubGlobal("print", print);
  await startCall(saved);
  fireEvent.click(await screen.findByText("Print this page"));
  expect(print).toHaveBeenCalledOnce();
});
