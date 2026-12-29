import {
  type AgentState,
  BarVisualizer,
  useTranscriptions,
  useVoiceAssistant,
} from "@livekit/components-react";

const LABELS: Partial<Record<AgentState, string>> = {
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Noor is speaking",
  failed: "Noor didn't pick up. End the call and try again.",
};

export function Conversation() {
  const { state, audioTrack, agent } = useVoiceAssistant();
  const lines = useTranscriptions();

  return (
    <section>
      <BarVisualizer state={state} track={audioTrack} barCount={5} />
      <p role="status">{LABELS[state] ?? "Connecting you to Noor"}</p>
      <ol>
        {lines.map(({ text, streamInfo, participantInfo }) => (
          <li key={streamInfo.id}>
            <b>
              {participantInfo.identity === agent?.identity ? "Noor" : "You"}
            </b>{" "}
            {text}
          </li>
        ))}
      </ol>
    </section>
  );
}
