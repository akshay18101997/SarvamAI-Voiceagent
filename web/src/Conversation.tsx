import {
  type AgentState,
  useConnectionState,
  useTranscriptions,
  useVoiceAssistant,
} from "@livekit/components-react";
import { ConnectionState } from "livekit-client";
import { useEffect } from "react";
import { Title } from "./Title";

/** How long to wait for Lakshmi. LiveKit never says that she isn't coming. */
const ALONE_AFTER = 30_000;

const LABELS: Partial<Record<AgentState, string>> = {
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Lakshmi is speaking",
};

interface Props {
  onAlone: () => void;
  onHangUp: () => void;
}

export function Conversation({ onAlone, onHangUp }: Readonly<Props>) {
  const { state, agent } = useVoiceAssistant();
  const connection = useConnectionState();
  const lines = useTranscriptions();
  const here = state in LABELS;

  useEffect(() => {
    if (here) return;
    const waiting = setTimeout(onAlone, ALONE_AFTER);
    return () => {
      clearTimeout(waiting);
    };
  }, [here, onAlone]);

  const reconnecting =
    connection === ConnectionState.Reconnecting ||
    connection === ConnectionState.SignalReconnecting;
  const shown = reconnecting ? "reconnecting" : state;
  const label = reconnecting ? "Reconnecting" : (LABELS[state] ?? "Connecting");

  return (
    <section className="panel conversation">
      <Title>Your call with Lakshmi</Title>
      <div className="controls">
        <p role="status" className="state" data-state={shown}>
          {label}
        </p>
        <button className="end" onClick={onHangUp}>
          End call
        </button>
      </div>
      <div
        className="lines"
        role="region"
        aria-label="Conversation"
        tabIndex={0}
      >
        <ol aria-label="What you've both said">
          {lines.map(({ text, streamInfo, participantInfo }) => {
            const hers = participantInfo.identity === agent?.identity;
            return (
              <li key={streamInfo.id} className={hers ? "hers" : "yours"}>
                <b>{hers ? "Lakshmi" : "You"}</b> {text}
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
