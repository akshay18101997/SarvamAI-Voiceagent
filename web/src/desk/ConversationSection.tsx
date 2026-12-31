import type { CallRecord, Turn } from "../types";
import { conversationText, speakerOf, whenSaid } from "./conversationText";
import { CopyButton } from "./CopyButton";

function SaidLine({ turn }: Readonly<{ turn: Turn }>) {
  return (
    <li className={turn.speaker === "lakshmi" ? "hers" : "yours"}>
      <b>{speakerOf(turn)}</b> <span className="note">{whenSaid(turn)}</span>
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
      {call.words_to_copy && call.turns.length > 0 && (
        <>
          <CopyButton text={conversationText(call, call.words_to_copy)}>
            Copy conversation
          </CopyButton>
          <p className="note">
            The copy hides the customer&rsquo;s name, mobile and email. It keeps
            everything else they said, such as their income.
          </p>
        </>
      )}
      <ol className="said">
        {call.turns.map((turn, place) => (
          <SaidLine key={`${turn.said_at} ${String(place)}`} turn={turn} />
        ))}
      </ol>
    </section>
  );
}
