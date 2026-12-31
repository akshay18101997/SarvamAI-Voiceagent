import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { App } from "../App";
import type { CallRecord } from "../types";

const PASSCODE = "a-made-up-passcode";
export const at = (minute: number) =>
  `2027-01-11T10:${String(minute).padStart(2, "0")}:00+05:30`;
const consent = {
  full_name: "Asha Menon",
  mobile: "+91 98000 00101",
  consent_words: "yes, please go ahead",
  consented_at: at(4),
};
export const RECORD: CallRecord = {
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
export const EMPTY = {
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

export function stubDesk(pages: Record<string, unknown>) {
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

export function open(hash: string, passcode = PASSCODE) {
  window.location.hash = hash;
  render(<App />);
  fireEvent.change(screen.getByLabelText("Passcode"), {
    target: { value: passcode },
  });
  fireEvent.click(screen.getByText("Open"));
}
