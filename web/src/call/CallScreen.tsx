import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import type { Call } from "../types";
import { Beside } from "./Beside";
import type { Starting } from "./CallButton";
import { Conversation } from "./Conversation";
import { Ended } from "./Ended";
import { KeyFacts } from "./KeyFacts";
import { PROBLEMS } from "./problems";
import { Start } from "./Start";
import { useCallView } from "./useCallView";
import { type Stop, useStop } from "./useStop";

/** What to say when a call stops, before Lakshmi joined it and after. */
const BEFORE: Record<Stop, string> = {
  hungUp: "",
  lakshmiLeft: PROBLEMS.brokeDown,
  microphone: PROBLEMS.microphone,
  connection: PROBLEMS.notConnected,
  nobody: PROBLEMS.notJoined,
};
const AFTER: Record<Stop, string> = {
  hungUp: "",
  lakshmiLeft: "",
  microphone: PROBLEMS.microphone,
  connection: PROBLEMS.dropped,
  nobody: PROBLEMS.dropped,
};

type Props = Readonly<{ call: Call } & Starting>;

export function CallScreen({ call, ...button }: Props) {
  const { stop, onRoom, onAlone, onHangUp } = useStop();
  const view = useCallView(call.call_id, !stop);

  if (stop && view && view.status !== "waiting") {
    const stopped = view.broke_down ? PROBLEMS.brokeDown : AFTER[stop];
    return <Ended {...button} view={view} stopped={stopped} />;
  }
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
      {...onRoom}
    >
      <RoomAudioRenderer />
      <Conversation onAlone={onAlone} onHangUp={onHangUp} />
      <Beside callId={call.call_id} view={view} />
      {view && <KeyFacts view={view} />}
    </LiveKitRoom>
  );
}
