import { fullTime } from "../shared/format";
import { Mono, Pairs } from "../shared/Pairs";
import { Title } from "../shared/Title";
import type { CallRecord } from "../types";
import { howItEnded, howLong } from "./outcomes";
import { replyTimes } from "./replyTimes";

/** When a call was, how it went and how quickly Lakshmi replied. */
export function SummarySection({ call }: Readonly<{ call: CallRecord }>) {
  return (
    <section className="panel">
      <Title>{fullTime(call.created_at)}</Title>
      <p className="note">Times are India time.</p>
      <Pairs
        pairs={[
          ["How it ended", howItEnded(call)],
          ["Card", call.card ?? "None"],
          ["Reference", <Mono text={call.references.join(" ") || "None"} />],
          ["Length", howLong(call)],
          ["Reply times", replyTimes(call)],
        ]}
      />
    </section>
  );
}
