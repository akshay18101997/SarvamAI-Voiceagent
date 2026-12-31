import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { at, EMPTY, open, RECORD, stubDesk } from "./deskForTests";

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

it("shows Lakshmi's instructions, with nothing to edit", async () => {
  stubDesk({ calls: [], instructions: { instructions: "You are Lakshmi." } });
  open("#/desk/instructions");
  expect(await screen.findByText("You are Lakshmi.")).toBeTruthy();
  expect((await heading()).textContent).toBe("Lakshmi’s instructions");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
