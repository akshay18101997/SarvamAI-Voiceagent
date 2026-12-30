import type { AgentState } from "@livekit/components-react";

/** What Lakshmi is doing, in words, once she has joined. */
export const LABELS: Partial<Record<AgentState, string>> = {
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Lakshmi is speaking",
};
