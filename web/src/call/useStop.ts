import { DisconnectReason } from "livekit-client";
import { useCallback, useState } from "react";

export type Stop =
  "hungUp" | "lakshmiLeft" | "microphone" | "connection" | "nobody";

function whoStopped(reason?: DisconnectReason): Stop {
  if (reason === DisconnectReason.CLIENT_INITIATED) return "hungUp";
  if (reason === DisconnectReason.ROOM_DELETED) return "lakshmiLeft";
  return "connection";
}

/** Remember why a call stopped. The first reason is the one that counts. */
export function useStop() {
  const [stop, setStop] = useState<Stop>();

  // LiveKitRoom connects again whenever one of these changes.
  const onError = useCallback(() => {
    setStop((first) => first ?? "connection");
  }, []);
  const onDisconnected = useCallback((reason?: DisconnectReason) => {
    setStop((first) => first ?? whoStopped(reason));
  }, []);
  const onMediaDeviceFailure = useCallback(() => {
    setStop((first) => first ?? "microphone");
  }, []);
  const onAlone = useCallback(() => {
    setStop((first) => first ?? "nobody");
  }, []);
  const onHangUp = useCallback(() => {
    setStop("hungUp");
  }, []);

  return {
    stop,
    onRoom: { onError, onDisconnected, onMediaDeviceFailure },
    onAlone,
    onHangUp,
  };
}
