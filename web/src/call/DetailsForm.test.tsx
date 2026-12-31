import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import {
  livekit,
  pressStart,
  region,
  saved,
  startCall,
  stubBackend,
} from "../../testing/call";
import { App } from "../App";
import type { CallView } from "../types";

const READY = { can_type_details: true, details: saved.details };
const box = (name: RegExp) =>
  screen.getByRole<HTMLInputElement>("textbox", { name });
const type = (name: RegExp, value: string) => {
  fireEvent.change(box(name), { target: { value } });
};
const send = () => {
  fireEvent.click(screen.getByText("Send to Lakshmi"));
};

/** Open the form on a call where the backend answers what's typed like this. */
async function openForm(
  typed?: () => Promise<Response>,
  view: Partial<CallView> = READY,
) {
  const fetched = stubBackend(view, 200, typed);
  render(<App />);
  pressStart();
  fireEvent.click(await screen.findByText("Type them yourself"));
  return fetched;
}

const refuse = (fields?: string[], detail = "") =>
  vi.fn(() =>
    Promise.resolve(
      Response.json({ detail, fields }, { status: fields ? 422 : 409 }),
    ),
  );

it("can't be opened before the key facts", async () => {
  await startCall({ card: saved.card });
  await region("India Bharat Horizon");
  expect(screen.queryByText("Type them yourself")).toBeNull();
});

it("can be opened before Lakshmi has taken anything down", async () => {
  await openForm(undefined, { can_type_details: true });
  expect(box(/Full name/).value).toBe("");
});

it("starts with what Lakshmi took down, a reminder and no autofill", async () => {
  await openForm();
  expect(box(/Full name/).value).toBe("Asha Menon");
  expect(document.activeElement).toBe(box(/Full name/));
  expect((await region("Your details")).textContent).toContain(
    "This is a demo. Please use fictitious details.",
  );
  for (const each of screen.getAllByRole("textbox"))
    expect(each.getAttribute("autocomplete")).toBe("off");
});

it("shows what's on the screen now, though Lakshmi changed it while it was open", async () => {
  const view = { ...READY };
  await openForm(undefined, view);
  type(/Full name/, "Asha K Menon");
  view.details = { ...saved.details, email: "asha.k@example.com" };
  const details = await region("Your details");
  await waitFor(
    () => {
      expect(details.textContent).toContain("asha.k@example.com");
    },
    { timeout: 3000 },
  );
  expect(box(/Full name/).value).toBe("Asha K Menon");
  expect(box(/Email/).value).toBe(saved.details.email);
});

it("sends what was typed, tells Lakshmi without saying what, and closes", async () => {
  const fetched = await openForm();
  type(/Email/, " ");
  send();
  const button = await screen.findByText("Type them yourself");
  await waitFor(() => {
    expect(document.activeElement).toBe(button);
  });
  const sent = fetched.mock.calls.find(([path]) =>
    path.endsWith("/typed-details"),
  );
  expect(sent?.[1]?.body).toBe(
    JSON.stringify({ ...saved.details, email: null }),
  );
  expect(livekit.performRpc).toHaveBeenLastCalledWith({
    destinationIdentity: "agent-1",
    method: "details_typed",
    payload: "",
  });
});

it("sends once, however often the button is pressed", async () => {
  const fetched = await openForm();
  send();
  send();
  await screen.findByText("Type them yourself");
  expect(
    fetched.mock.calls.filter(([path]) => path.endsWith("/typed-details")),
  ).toHaveLength(1);
});

it("shows what's wrong next to each field, and keeps what was typed", async () => {
  await openForm(refuse(["mobile", "email"]));
  type(/Mobile/, "12345");
  send();
  const problem = await screen.findByText(/ten digits, starting with/);
  const mobile = box(/Mobile/);
  expect(mobile.getAttribute("aria-describedby")).toBe(problem.id);
  expect(mobile.getAttribute("aria-invalid")).toBe("true");
  expect(mobile.value).toBe("12345");
  expect(document.activeElement).toBe(mobile);
  const spoken = screen.getAllByRole("alert").map((each) => each.textContent);
  expect(spoken).toEqual([
    expect.stringContaining("ten digits"),
    expect.stringContaining("like asha@example.com"),
  ]);
  expect(box(/Full name/).getAttribute("aria-invalid")).toBe("false");
  expect(livekit.performRpc).not.toHaveBeenCalledWith(
    expect.objectContaining({ method: "details_typed" }),
  );
});

it.each([
  [
    "the backend's own reason",
    refuse(undefined, "This call has ended."),
    "This call has ended.",
  ],
  [
    "a lost connection",
    () => Promise.reject(new Error("offline")),
    "We couldn't send your details.",
  ],
  [
    "a fault",
    () => Promise.resolve(new Response("", { status: 500 })),
    "We couldn't send your details.",
  ],
])("explains %s", async (_, typed, words) => {
  await openForm(typed);
  send();
  expect((await screen.findByRole("alert")).textContent).toContain(words);
  expect(box(/Mobile/).value).toBe("+91 98000 00101");
});

it.each([
  ["is lost", () => livekit.performRpc.mockRejectedValue(new Error("lost"))],
  ["has nobody to go to", () => (livekit.agent = undefined)],
])("asks the customer to tell Lakshmi when the message %s", async (_, fail) => {
  fail();
  await openForm();
  send();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Tell her you've typed them.",
  );
});

it("tells Lakshmi that someone is typing, but not at every letter", async () => {
  await openForm();
  for (const value of ["A", "As", "Ash"]) type(/Full name/, value);
  expect(livekit.performRpc).toHaveBeenCalledExactlyOnceWith({
    destinationIdentity: "agent-1",
    method: "typing",
    payload: "",
  });
});

it("can be closed without sending anything", async () => {
  const fetched = await openForm();
  fireEvent.click(screen.getByText("Cancel"));
  expect(await screen.findByText("Type them yourself")).toBeTruthy();
  expect(
    fetched.mock.calls.filter(([path]) => path.endsWith("/typed-details")),
  ).toEqual([]);
});
