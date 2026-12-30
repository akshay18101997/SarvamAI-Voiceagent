import { clock } from "../shared/format";
import type { CallRecord, Turn } from "../types";

function SaidLine({ turn }: Readonly<{ turn: Turn }>) {
  const hers = turn.speaker === "lakshmi";
  return (
    <li className={hers ? "hers" : "yours"}>
      <b>{hers ? "Lakshmi" : "Customer"}</b>{" "}
      <span className="note">
        {clock(turn.said_at)}
        {turn.wait_seconds !== null &&
          `, replied in ${turn.wait_seconds.toFixed(1)} s`}
      </span>
      <p>{turn.text}</p>
    </li>
  );
}

/** Everything that was said on a call. */
export function ConversationSection({ call }: Readonly<{ call: CallRecord }>) {
  return (
    <section className="panel" aria-labelledby="said-title">
      <h2 id="said-title">Conversation</h2>
      {call.turns.length === 0 && (
        <p>
          {call.status === "ended"
            ? "The call ended before Lakshmi or the customer said anything, so there are no words to show."
            : "Nothing has been said yet."}
        </p>
      )}
      <ol className="said">
        {call.turns.map((turn, place) => (
          <SaidLine key={`${turn.said_at} ${String(place)}`} turn={turn} />
        ))}
      </ol>
    </section>
  );
}
