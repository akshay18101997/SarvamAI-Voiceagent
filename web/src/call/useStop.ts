import { DisconnectReason } from "livekit-client";
import { useCallback, useState } from "react";

export type Stop = "hungUp" | "microphone" | "connection" | "nobody";

const AS_USUAL: (DisconnectReason | undefined)[] = [
  DisconnectReason.CLIENT_INITIATED,
  DisconnectReason.ROOM_DELETED,
];

/** Remember why a call stopped. The first reason is the one that counts. */
export function useStop() {
  const [stop, setStop] = useState<Stop>();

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
