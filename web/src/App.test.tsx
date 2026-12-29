import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("@livekit/components-react", () => ({
  LiveKitRoom: ({
    token,
    children,
  }: {
    token: string;
    children: ReactNode;
  }) => <div data-testid={token}>{children}</div>,
  RoomAudioRenderer: () => null,
  BarVisualizer: () => null,
  useVoiceAssistant: () => ({
    state: "listening",
    agent: { identity: "agent-1" },
  }),
  useTranscriptions: () => [
    {
      text: "Hello, I'm Lakshmi.",
      streamInfo: { id: "1" },
      participantInfo: { identity: "agent-1" },
    },
    {
      text: "Hi Lakshmi.",
      streamInfo: { id: "2" },
      participantInfo: { identity: "caller" },
    },
  ],
}));

function stubBackend(status: number) {
  const call = {
    call_id: "1",
    server_url: "wss://test",
    participant_token: "t",
  };
  const response = new Response(JSON.stringify(call), { status });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("starts a call, shows who said what, and ends it", async () => {
  stubBackend(200);
  render(<App />);
  fireEvent.click(screen.getByText("Start call"));
  expect((await screen.findByRole("status")).textContent).toBe("Listening");
  expect(
    screen.getAllByRole("listitem").map((line) => line.textContent),
  ).toEqual(["Lakshmi Hello, I'm Lakshmi.", "You Hi Lakshmi."]);
  fireEvent.click(screen.getByText("End call"));
  await waitFor(() => screen.getByText("Start call"));
});

it("shows that this is a demo before and during a call", async () => {
  const notice =
    "Demo only. India Bharat Bank is a made-up bank, not connected to any real bank. Please don't give real personal details.";
  stubBackend(200);
  render(<App />);
  expect(screen.getByText(notice)).toBeTruthy();
  fireEvent.click(screen.getByText("Start call"));
  await screen.findByRole("status");
  expect(screen.getByText(notice)).toBeTruthy();
});

it("says so when the backend can't create a call", async () => {
  stubBackend(503);
  render(<App />);
  fireEvent.click(screen.getByText("Start call"));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "can't take your call",
  );
});
