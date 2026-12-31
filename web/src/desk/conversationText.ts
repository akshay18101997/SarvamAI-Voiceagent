import { clock, fullTime } from "../shared/format";
import type { CallRecord, Turn } from "../types";
import { howItEnded } from "./outcomes";

export const speakerOf = (turn: Turn) =>
  turn.speaker === "lakshmi" ? "Lakshmi" : "Customer";

export function whenSaid({ said_at, wait_seconds }: Turn) {
  const wait =
    wait_seconds === null ? "" : `, replied in ${wait_seconds.toFixed(1)} s`;
  return `${clock(said_at)}${wait}`;
}

/** A call as text to paste elsewhere, from words that leave the customer out. */
export function conversationText(call: CallRecord, words: string[]) {
  const said = call.turns.map(
    (turn, place) =>
      `${speakerOf(turn)} ${whenSaid(turn)}\n${words[place] ?? "[hidden]"}`,
  );
  return [`${fullTime(call.created_at)}. ${howItEnded(call)}`, ...said].join(
    "\n\n",
  );
}
