/** What the tests of the caller's page share. LiveKit is made up, and so is the backend. */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { ConnectionState, DisconnectReason } from "livekit-client";
import type { ReactNode } from "react";
import { afterEach, beforeEach, vi } from "vitest";
import cards from "../../data/cards.json";
import bank from "../../data/company.json";
import { App } from "../src/App";
import type { CallView } from "../src/types";

interface Room {
  children: ReactNode;
  onDisconnected: (reason?: DisconnectReason) => void;
  onError: () => void;
  onMediaDeviceFailure: () => void;
}

const livekit = vi.hoisted(() => ({
  state: "listening",
  connection: "connected",
  room: {},
  performRpc: vi.fn(),
  agent: undefined as { identity: string } | undefined,
}));

vi.mock("@livekit/components-react", () => ({
  LiveKitRoom: (room: Room) => {
    livekit.room = room;
    return <div>{room.children}</div>;
  },
  RoomAudioRenderer: () => null,
  useRoomContext: () => ({
    localParticipant: { performRpc: livekit.performRpc },
  }),
  useConnectionState: () => livekit.connection,
  useVoiceAssistant: () => ({
    state: livekit.state,
    agent: livekit.agent,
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

export const room = () => livekit.room as Room;
export const [, , , horizon] = cards;
const consent = {
  full_name: "Asha Menon",
  mobile: "+91 98000 00101",
  consent_words: "yes",
  consented_at: "2027-01-11T10:05:00+05:30",
};
const application = {
  ...consent,
  reference: "APP-0001",
  card_id: "IB-HORIZON",
  email: "asha.menon@example.com",
};
export const callback = {
  ...consent,
  reference: "CB-0001",
  starts_at: "2027-01-12T11:00:00+05:30",
  topic: "The Horizon card",
};
const blank: CallView = {
  status: "in_progress",
  broke_down: false,
  card: null,
  comparison: null,
  details: null,
  can_type_details: false,
  application: null,
  application_card: null,
  callback: null,
  bank,
};
export const comparison = {
  spent: 1_344_000,
  spent_abroad: 864_000,
  currency_abroad: "USD",
  rupees_to_one: 90,
  rate_from: "2027-01-11",
  cards: [
    {
      card_id: "IB-HORIZON",
      name: "India Bharat Horizon",
      miles: 3_312_000,
      earned: 49_680,
      annual_fee: 0,
      fee_waived: true,
      fee_abroad: 15_292.8,
      left: 34_387.2,
    },
    {
      card_id: "IB-VOYAGER",
      name: "India Bharat Voyager",
      miles: 2_208_000,
      earned: 33_120,
      annual_fee: 3_538.82,
      fee_waived: false,
      fee_abroad: 20_390.4,
      left: 9_190.78,
    },
  ],
  not_available: [] as string[],
};
export const saved = {
  card: horizon,
  details: {
    full_name: "Asha Menon",
    mobile: "+91 98000 00101",
    email: "asha.menon@example.com",
  },
  application,
  application_card: horizon,
};

/** Answer the page's requests: a new call each time, then what's on it. */
export function stubBackend(
  view: Partial<CallView> = {},
  status = 200,
  typed: () => Promise<Response> = () => Promise.resolve(Response.json({})),
) {
  let calls = 0;
  type Fetch = (path: string, options?: RequestInit) => Promise<Response>;
  const fetched = vi.fn<Fetch>((path) => {
    if (path.endsWith("/typed-details")) return typed();
    if (path !== "/api/calls")
      return Promise.resolve(Response.json({ ...blank, ...view }));
    calls += 1;
    const call = {
      call_id: String(calls),
      server_url: "",
      participant_token: "",
    };
    const detail = "Lines are busy.";
    return Promise.resolve(Response.json({ ...call, detail }, { status }));
  });
  vi.stubGlobal("fetch", fetched);
  return fetched;
}

export function stubMicrophone(getUserMedia: () => Promise<unknown>) {
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
}

export function pressStart() {
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByText("Start call"));
}

/** Start a call, with this on it. */
export async function startCall(view: Partial<CallView> = {}) {
  stubBackend(view);
  render(<App />);
  pressStart();
  return screen.findByRole("status");
}

export const region = (name: RegExp | string) =>
  screen.findByRole("region", { name });

beforeEach(() => {
  livekit.state = "listening";
  livekit.connection = ConnectionState.Connected;
  livekit.agent = { identity: "agent-1" };
  livekit.performRpc = vi.fn(() => Promise.resolve(""));
  window.location.hash = "";
  Element.prototype.scrollIntoView = vi.fn();
  stubMicrophone(() =>
    Promise.resolve({ getTracks: () => [{ stop: vi.fn() }] }),
  );
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// Vitest lifts this above the imports, so it can't be exported where it's made.
export { livekit };
