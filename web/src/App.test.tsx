import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { ConnectionState, DisconnectReason } from "livekit-client";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import cards from "../../data/cards.json";
import bank from "../../data/company.json";
import type { CallView } from "./api";
import { App } from "./App";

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
}));

vi.mock("@livekit/components-react", () => ({
  LiveKitRoom: (room: Room) => {
    livekit.room = room;
    return <div>{room.children}</div>;
  },
  RoomAudioRenderer: () => null,
  useConnectionState: () => livekit.connection,
  useVoiceAssistant: () => ({
    state: livekit.state,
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

const room = () => livekit.room as Room;
const [, , , horizon] = cards;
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
const callback = {
  ...consent,
  reference: "CB-0001",
  starts_at: "2027-01-12T11:00:00+05:30",
  topic: "The Horizon card",
};
const blank: CallView = {
  status: "in_progress",
  card: null,
  details: null,
  application: null,
  application_card: null,
  callback: null,
  bank,
};
const saved = {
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
function stubBackend(view: Partial<CallView> = {}, status = 200) {
  let calls = 0;
  const fetched = vi.fn((path: string) => {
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

function stubMicrophone(getUserMedia: () => Promise<unknown>) {
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
}

function pressStart() {
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByText("Start call"));
}

async function startCall(view: Partial<CallView> = {}) {
  stubBackend(view);
  render(<App />);
  pressStart();
  return screen.findByRole("status");
}

const region = (name: RegExp | string) => screen.findByRole("region", { name });

beforeEach(() => {
  livekit.state = "listening";
  livekit.connection = ConnectionState.Connected;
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

it("shows the details until they're saved", async () => {
  await startCall({ details: saved.details });
  const { textContent } = await region("Your details");
  expect(textContent).toContain("Asha Menon");
  expect(textContent).toContain("+91 98000 00101");
  expect(textContent).toContain("Is something wrong? Tell Lakshmi.");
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

it("prints the Key Fact Statement", async () => {
  const print = vi.fn();
  vi.stubGlobal("print", print);
  await startCall(saved);
  fireEvent.click(await screen.findByText("Print this page"));
  expect(print).toHaveBeenCalledOnce();
});

it("says so when nothing was saved on a call", async () => {
  await startCall({ status: "ended", card: horizon });
  await region("India Bharat Horizon");
  act(() => {
    room().onDisconnected(DisconnectReason.ROOM_DELETED);
  });
  expect(screen.getByText(/You haven't applied for a card/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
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
