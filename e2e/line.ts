import { DatabaseSync } from "node:sqlite";
import {
  test as base,
  expect,
  type APIRequestContext,
  type Page,
  type WebSocketRoute,
} from "@playwright/test";

const { AGENT_API_KEY, DESK_PASSCODE, INDIA_BHARAT_DB } = process.env;

export const DEMO =
  "Demo only. India Bharat Bank is a fictitious bank, not connected to any real bank. Please don't give real personal details.";
export const UNDERSTOOD = "I understand this is a demo and not a real bank";
export const PASSCODE = DESK_PASSCODE ?? "";
export const ASHA = {
  full_name: "Asha Menon",
  mobile: "98000 00101",
  email: "asha.menon@example.com",
};
/** An eligibility check where one answer rules out every card. */
export const ONLY_SAYS_NO = {
  age: null,
  lives_in_india: null,
  has_pan_and_aadhaar: false,
  employment: null,
  months_in_work: null,
  monthly_income: null,
  monthly_debt_payments: null,
};
const CONSENT = { consent: true, consent_words: "yes, please go ahead" };

/** Plays Lakshmi's part, and the caller's, through the API. */
class Line {
  private turns = 0;

  constructor(
    private readonly request: APIRequestContext,
    readonly callId: string,
  ) {}

  async lakshmi(action: string, data: object = {}) {
    const response = await this.request.post(
      `/api/calls/${this.callId}/${action}`,
      { data, headers: { "X-Agent-Key": AGENT_API_KEY ?? "" } },
    );
    expect(response.ok(), await response.text()).toBe(true);
  }

  async says(speaker: "lakshmi" | "caller", text: string, wait?: number) {
    const turn = { speaker, text, wait_seconds: wait ?? null };
    await this.lakshmi("turns", { place: this.turns, ...turn });
    this.turns += 1;
  }

  /** Everything up to the customer's yes. */
  async upToYes(cardId: string, details = ASHA) {
    await this.lakshmi("eligibility", {
      age: 34,
      lives_in_india: true,
      has_pan_and_aadhaar: true,
      employment: "salaried",
      months_in_work: 26,
      monthly_income: 200000,
      monthly_debt_payments: 12500,
    });
    await this.lakshmi("card", { card_id: cardId });
    await this.lakshmi("key-facts", { card_id: cardId });
    await this.lakshmi("details", details);
    const { full_name, mobile, email } = details;
    await this.says("lakshmi", `${full_name}, ${mobile}, ${email}. Right?`, 2);
    await this.says("caller", "Yes, please go ahead.");
  }

  async apply(cardId: string, details = ASHA) {
    await this.upToYes(cardId, details);
    const application = { card_id: cardId, ...details, ...CONSENT };
    await this.lakshmi("application", application);
  }

  async bookCallback({ full_name, mobile } = ASHA) {
    await this.lakshmi("callback", {
      full_name,
      mobile,
      weekday: "Tuesday",
      date: "2027-01-12",
      time: "11:00",
      topic: "The Horizon card",
      ...CONSENT,
    });
  }

  async end(outcome: string | null = null) {
    await this.lakshmi("end", { outcome });
  }
}

export async function ring(request: APIRequestContext) {
  const response = await request.post("/api/calls");
  const { call_id } = (await response.json()) as { call_id: string };
  return new Line(request, call_id);
}

/** How long the page's LiveKit waits for a server's first message, in milliseconds. */
const GIVES_UP_AFTER = 5000;

/**
 * Take the place of LiveKit's server, which picks up and then says nothing. The page
 * doesn't give up on it, so a slow test never checks the page after a dropped call.
 */
export async function pickUp(page: Page) {
  await page.addInitScript((givesUpAfter) => {
    const wait = window.setTimeout.bind(window);
    const patient = (run: () => void, after?: number) =>
      after === givesUpAfter ? 0 : wait(run, after);
    Object.assign(window, { setTimeout: patient });
  }, GIVES_UP_AFTER);
  const picked: WebSocketRoute[] = [];
  await page.routeWebSocket(/127\.0\.0\.1:9/, (socket) => {
    picked.push(socket);
  });
  return {
    async drop() {
      await expect.poll(() => picked.length).toBeGreaterThan(0);
      for (const socket of picked) await socket.close();
    },
  };
}

/** Tick the demo box, and press Start call. */
export async function pressStart(page: Page) {
  await page.getByLabel(UNDERSTOOD).check();
  await page.getByRole("button", { name: "Start call" }).click();
}

/** Start a call, and have Lakshmi join. */
export async function startCall(page: Page) {
  const created = page.waitForResponse("/api/calls");
  await pressStart(page);
  const { call_id } = (await (await created).json()) as { call_id: string };
  const line = new Line(page.request, call_id);
  await line.lakshmi("start");
  return line;
}

export async function openDesk(page: Page, address = "/#/desk") {
  await page.goto(address);
  await page.getByLabel("Passcode").fill(PASSCODE);
  await page.getByRole("button", { name: "Open" }).click();
}

export const test = base.extend<{ emptyBank: undefined }>({
  emptyBank: [
    async ({ request }, use) => {
      await request.get("/api/health");
      const database = new DatabaseSync(INDIA_BHARAT_DB ?? "");
      const tables = database
        .prepare("SELECT name FROM sqlite_master WHERE type = 'table'")
        .all()
        .map(({ name }) => String(name));
      database.exec("PRAGMA foreign_keys = OFF");
      for (const table of tables) database.exec(`DELETE FROM "${table}"`);
      database.close();
      await use(undefined);
    },
    { auto: true },
  ],
});
