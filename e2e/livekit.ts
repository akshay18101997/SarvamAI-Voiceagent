import type { Page } from "@playwright/test";

type State = "listening" | "thinking" | "speaking";
type Said = [speaker: "Lakshmi" | "You", text: string];

export const TALK: Said[] = [
  [
    "Lakshmi",
    "Hello, I'm Lakshmi, the AI assistant for India Bharat Bank. This is a demo, and the bank is fictitious. Is now a good time?",
  ],
  ["You", "Yes. I'd like a card for travel."],
  ["Lakshmi", "How often do you travel in a year?"],
  ["You", "Four or five times, mostly inside India."],
  ["Lakshmi", "Do you pay your card off in full each month?"],
  ["You", "Yes, always."],
  [
    "Lakshmi",
    "Voyager would suit you. You earn miles on everything, and you travel often enough to use them.",
  ],
];

/** The page's own LiveKit, except for what it hears about the call. */
const HOOKS = `
const now = () => globalThis.livekit;
export const useVoiceAssistant = () => ({ state: now().state, agent: { identity: "Lakshmi" } });
export const useRoomContext = () => ({
  localParticipant: { performRpc: async (sent) => { (globalThis.told ??= []).push(sent); } },
});
export const useTranscriptions = () =>
  now().talk.map(([identity, text], id) => ({ text, streamInfo: { id }, participantInfo: { identity } }));
`;

/** Have the page show a state and a conversation. It notices within a second. */
export async function show(page: Page, state: State, talk = TALK) {
  await page.evaluate(
    (livekit) => {
      Object.assign(globalThis, { livekit });
    },
    { state, talk },
  );
}

/** Return the messages the page has sent to Lakshmi. */
export const told = (page: Page) =>
  page.evaluate(
    () => (globalThis as { told?: { method: string; payload: string }[] }).told,
  );

/** Take the place of what LiveKit tells the page. Use it before opening the page. */
export async function standIn(page: Page, state: State = "listening") {
  await page.addInitScript(
    (livekit) => {
      Object.assign(globalThis, { livekit });
    },
    { state, talk: TALK },
  );
  await page.route(/@livekit_components-react\.js(?!.*real)/, (route) => {
    const real = `${route.request().url()}&real`;
    return route.fulfill({
      contentType: "text/javascript",
      body: `export * from ${JSON.stringify(real)};${HOOKS}`,
    });
  });
}
