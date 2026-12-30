import { useVoiceAssistant } from "@livekit/components-react";
import { useEffect } from "react";
import { Title } from "../shared/Title";
import { LakshmisState } from "./LakshmisState";
import { Lines } from "./Lines";
import { LABELS } from "./labels";

/** How long to wait for Lakshmi. LiveKit never says that she isn't coming. */
const ALONE_AFTER = 30_000;

interface Props {
  onAlone: () => void;
  onHangUp: () => void;
}

export function Conversation({ onAlone, onHangUp }: Readonly<Props>) {
  const { state, agent } = useVoiceAssistant();
  const here = state in LABELS;

  useEffect(() => {
    if (here) return;
    const waiting = setTimeout(onAlone, ALONE_AFTER);
    return () => {
      clearTimeout(waiting);
    };
  }, [here, onAlone]);

  return (
    <section className="panel conversation">
      <Title>Your call with Lakshmi</Title>
      <div className="controls">
        <LakshmisState state={state} />
        <button className="end" onClick={onHangUp}>
          End call
        </button>
      </div>
      <Lines lakshmi={agent?.identity} />
    </section>
  );
}
