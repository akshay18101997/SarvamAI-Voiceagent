import { act, fireEvent, screen, within } from "@testing-library/react";
import { ConnectionState, DisconnectReason } from "livekit-client";
import { expect, it, vi } from "vitest";
import {
  comparison,
  horizon,
  livekit,
  region,
  room,
  saved,
  startCall,
} from "../../testing/call";
import type { CallView } from "../types";

it.each([
  ["listening", ConnectionState.Connected, "Listening"],
  ["thinking", ConnectionState.Connected, "Thinking"],
  ["speaking", ConnectionState.Connected, "Lakshmi is speaking"],
  ["connecting", ConnectionState.Connecting, "Connecting"],
  ["listening", ConnectionState.Reconnecting, "Reconnecting"],
])("puts the state in words: %s, %s", async (state, connection, words) => {
  Object.assign(livekit, { state, connection });
  expect((await startCall()).textContent).toBe(words);
});

it("shows who said what", async () => {
  await startCall();
  const lines = screen.getByRole("list", { name: "What you've both said" });
  expect(
    within(lines)
      .getAllByRole("listitem")
      .map((line) => line.textContent),
  ).toEqual(["Lakshmi Hello, I'm Lakshmi.", "You Hi Lakshmi."]);
});

it("keeps the reference after a call, and can start another", async () => {
  await startCall({ ...saved, status: "ended" });
  await region("Application received");
  fireEvent.click(screen.getByText("End call"));
  expect(document.activeElement?.textContent).toBe("Your call has ended");
  expect(screen.getAllByText("APP-0001")).toHaveLength(2);
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(screen.getByText("Start another call"));
  expect(await screen.findByRole("status")).toBeTruthy();
});

it.each([
  ["Lakshmi", DisconnectReason.ROOM_DELETED],
  ["the caller", DisconnectReason.CLIENT_INITIATED],
])(
  "says so when nothing was saved and %s ended the call",
  async (_, reason) => {
    await startCall({ status: "ended", card: horizon });
    await region("India Bharat Horizon");
    act(() => {
      room().onDisconnected(reason);
    });
    expect(screen.getByText(/You haven't applied for a card/)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  },
);

it("leaves the two cards on the page when the call ends", async () => {
  await startCall({ status: "ended", comparison });
  await region("Your year with each card");
  act(() => {
    room().onDisconnected(DisconnectReason.ROOM_DELETED);
  });
  expect(screen.getByText("Your call has ended")).toBeTruthy();
  const { textContent } = await region("Your year with each card");
  expect(textContent).toContain("₹34,387");
});

it("says it isn't the caller's fault when a call breaks down", async () => {
  await startCall({ status: "ended", broke_down: true, card: horizon });
  await region("India Bharat Horizon");
  act(() => {
    room().onDisconnected(DisconnectReason.ROOM_DELETED);
  });
  expect(screen.getByRole("alert").textContent).toBe(
    "Lakshmi isn't available right now. The problem is on our side, so please try again later.",
  );
});

it.each([
  [
    "in_progress",
    () => {
      room().onDisconnected();
    },
    "The call dropped",
  ],
  [
    "in_progress",
    () => {
      room().onError();
    },
    "The call dropped",
  ],
  [
    "waiting",
    () => {
      room().onError();
    },
    "didn't connect",
  ],
  [
    "waiting",
    () => {
      room().onDisconnected(DisconnectReason.ROOM_DELETED);
    },
    "isn't available right now",
  ],
  [
    "waiting",
    () => {
      room().onMediaDeviceFailure();
    },
    "can't hear you",
  ],
] as const)(
  "explains a call that stops while %s",
  async (status, stop, says) => {
    await startCall({ status, card: horizon });
    await region("India Bharat Horizon");
    act(stop);
    expect(screen.getByRole("alert").textContent).toContain(says);
  },
);

it("asks once more when a call stops before it was seen to start", async () => {
  const view: Partial<CallView> = { status: "waiting" };
  await startCall(view);
  await act(() => Promise.resolve()); // The page has seen that she isn't here yet.
  Object.assign(view, { status: "ended", broke_down: true });
  act(() => {
    room().onError();
  });
  expect(await screen.findByText("Your call has ended")).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("on our side");
});

it("says so when Lakshmi doesn't join", async () => {
  livekit.state = "connecting";
  vi.useFakeTimers({ shouldAdvanceTime: true });
  await startCall({ status: "waiting" });
  await act(() => Promise.resolve()); // The wait has begun once this is done.
  act(() => {
    vi.advanceTimersByTime(30_000);
  });
  expect(screen.getByRole("alert").textContent).toContain("didn't join");
  expect(screen.getByText("Start call")).toBeTruthy();
});
