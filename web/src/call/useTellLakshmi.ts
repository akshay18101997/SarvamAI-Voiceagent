import { useRoomContext, useVoiceAssistant } from "@livekit/components-react";
import { useRef } from "react";

/** Often enough that Lakshmi doesn't ask whether someone who's typing is still there. */
const EVERY = 5000;

/** Tell Lakshmi that something is being typed, or has been. It never says what. */
export function useTellLakshmi() {
  const { localParticipant } = useRoomContext();
  const { agent } = useVoiceAssistant();
  const lastTold = useRef(0);

  async function tell(method: "typing" | "details_typed") {
    if (!agent) return false;
    try {
      const destinationIdentity = agent.identity;
      await localParticipant.performRpc({
        destinationIdentity,
        method,
        payload: "",
      });
      return true;
    } catch {
      return false;
    }
  }

  function onTyping() {
    if (Date.now() - lastTold.current < EVERY) return;
    lastTold.current = Date.now();
    void tell("typing");
  }

  return { tellTyped: () => tell("details_typed"), onTyping };
}
