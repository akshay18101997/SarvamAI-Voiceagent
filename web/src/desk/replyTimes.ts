import type { CallRecord } from "../types";

/** The median and the slowest of Lakshmi's replies on a call. */
export function replyTimes({ turns }: CallRecord) {
  const waits = turns
    .flatMap(({ wait_seconds }) => wait_seconds ?? [])
    .sort((a, b) => a - b);
  const middle = waits.at(Math.floor((waits.length - 1) / 2));
  const upper = waits.at(Math.ceil((waits.length - 1) / 2));
  const slowest = waits.at(-1);
  if (middle === undefined || upper === undefined || slowest === undefined)
    return "None measured";
  const median = (middle + upper) / 2;
  return `Median ${median.toFixed(1)} s, slowest ${slowest.toFixed(1)} s`;
}
