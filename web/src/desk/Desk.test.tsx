import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../App";
import type { CallRecord } from "../types";

const PASSCODE = "a-made-up-passcode";
const at = (minute: number) =>
  `2027-01-11T10:${String(minute).padStart(2, "0")}:00+05:30`;
const consent = {
  full_name: "Asha Menon",
  mobile: "+91 98000 00101",
  consent_words: "yes, please go ahead",
  consented_at: at(4),
};
const RECORD: CallRecord = {
  call_id: "1",
  status: "ended",
  outcome: "application",
  created_at: at(0),
  started_at: at(0),
  ended_at: at(5),
  card: "India Bharat Voyager",
  references: ["APP-0001", "CB-0001"],
  figures_to_check: [],
  turns: [
    { speaker: "lakshmi", text: "Hello", wait_seconds: null, said_at: at(0) },
    { speaker: "caller", text: "Hi", wait_seconds: null, said_at: at(1) },
    { speaker: "lakshmi", text: "One", wait_seconds: 1.5, said_at: at(2) },
    { speaker: "lakshmi", text: "Two", wait_seconds: 2.5, said_at: at(3) },
  ],
  words_to_copy: ["Hello", "Hi, I'm [hidden]", "One", "Two"],
  eligibility_checks: [
    {
      customer: {
        age: 34,
        lives_in_india: true,
        has_pan_and_aadhaar: true,
        employment: "self_employed",
        months_in_work: 26,
        monthly_income: 125000,
        monthly_debt_payments: 0,
      },
      result: [
        { card_id: "IB-VOYAGER", likely: true, reason: null },
        { card_id: "IB-HORIZON", likely: false, reason: "Income is too low." },
      ],
      checked_at: at(2),
    },
  ],
  key_facts_read: [{ card_id: "IB-VOYAGER", read_at: at(3) }],
  application: {
    ...consent,
    reference: "APP-0001",
    card_id: "IB-VOYAGER",
    email: "asha.menon@example.com",
  },
  callback: {
    ...consent,
    reference: "CB-0001",
    starts_at: "2027-01-12T11:00:00+05:30",
    topic: "The Horizon card",
  },
  card_names: {
    "IB-VOYAGER": "India Bharat Voyager",
    "IB-HORIZON": "India Bharat Horizon",
  },
};
const EMPTY = {
  outcome: null,
  card: null,
  references: [],
  turns: [],
  words_to_copy: null,
  eligibility_checks: [],
  key_facts_read: [],
  application: null,
  callback: null,
};

function stubDesk(pages: Record<string, unknown>) {
  const fetched = vi.fn((path: string, { headers }: RequestInit) => {
    const sent = new Headers(headers).get("X-Desk-Passcode");
    const page = pages[path.replace("/api/desk/", "")];
    const found = page ? 200 : 404;
    const status = sent === PASSCODE ? found : 401;
    return Promise.resolve(Response.json(page ?? {}, { status }));
  });
  vi.stubGlobal("fetch", fetched);
  return fetched;
}

function open(hash: string, passcode = PASSCODE) {
  window.location.hash = hash;
  render(<App />);
  fireEvent.change(screen.getByLabelText("Passcode"), {
    target: { value: passcode },
  });
  fireEvent.click(screen.getByText("Open"));
}

const heading = () => screen.findByRole("heading", { level: 1 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("refuses a wrong passcode", async () => {
  stubDesk({ calls: [] });
  open("#/desk", "a guess");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "That isn't the team's passcode",
  );
});

it("says how long to wait after too many wrong passcodes", async () => {
  const detail = "Too many wrong passcodes. Try again in 1 minute.";
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(Response.json({ detail }, { status: 429 })),
  );
  open("#/desk", "a guess");
  expect((await screen.findByRole("alert")).textContent).toBe(detail);
});

it("says so when the backend doesn't answer", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  open("#/desk");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "can't reach the bank's records",
  );
});

it("says so when there are no calls", async () => {
  const fetched = stubDesk({ calls: [] });
  open("#/desk");
  expect(await screen.findByText(/There are no calls yet/)).toBeTruthy();
  for (const [path] of fetched.mock.calls) expect(path).toBe("/api/desk/calls");
});

it("lists the calls", async () => {
  const waiting = { ...RECORD, ...EMPTY, started_at: null, ended_at: null };
  const going = { ...waiting, started_at: at(0) };
  stubDesk({
    calls: [
      { ...waiting, call_id: "4", status: "waiting" },
      { ...going, call_id: "3", status: "in_progress" },
      { ...waiting, call_id: "2", ended_at: at(2), outcome: "no_outcome" },
      { ...going, call_id: "5", ended_at: at(0), outcome: "broke_down" },
      RECORD,
    ],
  });
  open("#/desk");
  await screen.findByRole("table");
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows.map((row) => row.textContent)).toEqual([
    "11 Jan, 10:00 AMWaiting for LakshmiNoneNoneNoneOpen file",
    "11 Jan, 10:00 AMStill goingNoneNoneStill goingOpen file",
    "11 Jan, 10:00 AMNever startedNoneNoneNoneOpen file",
    "11 Jan, 10:00 AMCall broke downNoneNone0:00Open file",
    "11 Jan, 10:00 AMApplication receivedIndia Bharat VoyagerAPP-0001\nCB-00015:00Open file",
  ]);
  fireEvent.click(screen.getByText("Refresh"));
  expect(await screen.findByRole("table")).toBeTruthy();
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

it("marks a call where she gave a figure that nothing explains", async () => {
  const wrong = "That's 3.6 lakh miles a year.";
  const marked = { ...RECORD, figures_to_check: [wrong] };
  stubDesk({ calls: [marked, RECORD], "calls/1": marked });
  open("#/desk");
  await screen.findByRole("table");
  expect(screen.getAllByText("Check figures")).toHaveLength(1);
  window.location.hash = "#/desk/calls/1";
  const figures = await screen.findByRole("region", {
    name: "Figures to check",
  });
  expect(figures.textContent).toContain(wrong);
  expect(figures.textContent).toContain("It may still be right");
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

it("shows Lakshmi's instructions, with nothing to edit", async () => {
  stubDesk({ calls: [], instructions: { instructions: "You are Lakshmi." } });
  open("#/desk/instructions");
  expect(await screen.findByText("You are Lakshmi.")).toBeTruthy();
  expect((await heading()).textContent).toBe("Lakshmi’s instructions");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
