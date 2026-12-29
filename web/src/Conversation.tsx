import {
  type AgentState,
  BarVisualizer,
  useTranscriptions,
  useVoiceAssistant,
} from "@livekit/components-react";

const LABELS: Partial<Record<AgentState, string>> = {
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Lakshmi is speaking",
  failed: "Lakshmi didn't pick up. End the call and try again.",
};

export function Conversation() {
  const { state, audioTrack, agent } = useVoiceAssistant();
  const lines = useTranscriptions();

  return (
    <section>
      <BarVisualizer state={state} track={audioTrack} barCount={5} />
      <p role="status">{LABELS[state] ?? "Connecting you to Lakshmi"}</p>
      <ol>
        {lines.map(({ text, streamInfo, participantInfo }) => (
          <li key={streamInfo.id}>
            <b>
              {participantInfo.identity === agent?.identity ? "Lakshmi" : "You"}
            </b>{" "}
            {text}
          </li>
        ))}
      </ol>
    </section>
  );
}
