import { type AgentState, useConnectionState } from "@livekit/components-react";
import { ConnectionState } from "livekit-client";
import { LABELS } from "./labels";

/** Whether Lakshmi is listening, thinking or speaking. */
export function LakshmisState({ state }: Readonly<{ state: AgentState }>) {
  const connection = useConnectionState();
  const reconnecting =
    connection === ConnectionState.Reconnecting ||
    connection === ConnectionState.SignalReconnecting;
  return (
    <p
      role="status"
      className="state"
      data-state={reconnecting ? "reconnecting" : state}
    >
      {reconnecting ? "Reconnecting" : (LABELS[state] ?? "Connecting")}
    </p>
  );
}
