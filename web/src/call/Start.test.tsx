import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { pressStart, stubBackend, stubMicrophone } from "../../testing/call";
import { App } from "../App";

it("asks the backend for nothing until Start call is pressed", async () => {
  const fetched = stubBackend();
  render(<App />);
  expect(fetched).not.toHaveBeenCalled();
  pressStart();
  await screen.findByRole("status");
  expect(fetched.mock.calls[0]).toEqual(["/api/calls", { method: "POST" }]);
});

it("starts no call until the visitor understands it's a demo", async () => {
  const fetched = stubBackend();
  render(<App />);
  fireEvent.click(screen.getByText("Start call"));
  expect((await screen.findByRole("alert")).textContent).toContain("Tick the");
  expect(fetched).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(screen.queryByRole("alert")).toBeNull();
});

it("says that she's an AI and that the call is written down", () => {
  render(<App />);
  expect(screen.getByText(/an AI assistant, not a person/)).toBeTruthy();
  expect(screen.getByText(/is written down and kept/)).toBeTruthy();
});

it.each([
  [429, "Lines are busy."],
  [503, "Lines are busy."],
  [500, "can't take your call"],
])("explains a %i from the backend", async (status, says) => {
  stubBackend({}, status);
  render(<App />);
  pressStart();
  expect((await screen.findByRole("alert")).textContent).toContain(says);
});

it("makes no call when the microphone is blocked", async () => {
  const fetched = stubBackend();
  stubMicrophone(() => Promise.reject(new Error("Permission denied")));
  render(<App />);
  pressStart();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "allow it in your browser's settings",
  );
  expect(fetched).not.toHaveBeenCalled();
});
