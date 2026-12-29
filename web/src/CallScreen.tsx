import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { DisconnectReason } from "livekit-client";
import { useCallback, useState } from "react";
import type { Call } from "./api";
import type { Starting } from "./CallButton";
import { CardPanel } from "./CardPanel";
import { Conversation } from "./Conversation";
import { Ended } from "./Ended";
import { KeyFacts } from "./KeyFacts";
import { PROBLEMS } from "./problems";
import { DetailsPanel, SavedPanels } from "./Saved";
import { Start } from "./Start";
import { useCallView } from "./useCallView";

type Stop = "hungUp" | "microphone" | "connection" | "nobody";

/** What to say when a call stops, before Lakshmi joined it and after. */
const BEFORE: Record<Stop, string> = {
  hungUp: "",
  microphone: PROBLEMS.microphone,
  connection: PROBLEMS.notConnected,
  nobody: PROBLEMS.notJoined,
};
const AFTER: Record<Stop, string> = {
  hungUp: "",
  microphone: PROBLEMS.microphone,
  connection: PROBLEMS.dropped,
  nobody: PROBLEMS.dropped,
};
const AS_USUAL: (DisconnectReason | undefined)[] = [
  DisconnectReason.CLIENT_INITIATED,
  DisconnectReason.ROOM_DELETED,
];

type Props = Readonly<{ call: Call } & Starting>;

export function CallScreen({ call, ...button }: Props) {
  const [stop, setStop] = useState<Stop>();
  const view = useCallView(call.call_id, !stop);

  // LiveKitRoom connects again whenever one of these changes.
  const onError = useCallback(() => {
    setStop((first) => first ?? "connection");
  }, []);
  const onDisconnected = useCallback((reason?: DisconnectReason) => {
    setStop(
      (first) => first ?? (AS_USUAL.includes(reason) ? "hungUp" : "connection"),
    );
  }, []);
  const onMediaDeviceFailure = useCallback(() => {
    setStop((first) => first ?? "microphone");
  }, []);
  const onAlone = useCallback(() => {
    setStop((first) => first ?? "nobody");
  }, []);

  if (stop && view && view.status !== "waiting")
    return <Ended {...button} view={view} dropped={AFTER[stop]} />;
  if (stop) {
    const problem = button.starting ? "" : button.problem || BEFORE[stop];
    return <Start {...button} problem={problem} />;
  }

  return (
    <LiveKitRoom
      className="call"
      serverUrl={call.server_url}
      token={call.participant_token}
      audio
      onError={onError}
      onDisconnected={onDisconnected}
      onMediaDeviceFailure={onMediaDeviceFailure}
    >
      <RoomAudioRenderer />
      <Conversation
        onAlone={onAlone}
        onHangUp={() => {
          setStop("hungUp");
        }}
      />
      {view && (
        <div className="beside">
          <SavedPanels view={view} />
          <DetailsPanel view={view} />
          {view.card && <CardPanel card={view.card} bank={view.bank} />}
        </div>
      )}
      {view && <KeyFacts view={view} />}
    </LiveKitRoom>
  );
}
