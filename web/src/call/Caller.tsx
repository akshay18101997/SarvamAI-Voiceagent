import { useState } from "react";
import { ask, Refused } from "../api";
import type { Call } from "../types";
import { CallScreen } from "./CallScreen";
import { Start } from "./Start";
import { PROBLEMS } from "./problems";

/** Ask for the microphone before the call, so a blocked one doesn't take up a line. */
async function checkMicrophone() {
  const sound = await navigator.mediaDevices.getUserMedia({ audio: true });
  for (const track of sound.getTracks()) track.stop();
}

export function Caller() {
  const [call, setCall] = useState<Call>();
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState("");

  async function start() {
    setStarting(true);
    setProblem("");
    try {
      await checkMicrophone();
      try {
        setCall(await ask<Call>("/api/calls", { method: "POST" }));
      } catch (error) {
        const said =
          error instanceof Refused && [429, 503].includes(error.status);
        setProblem((said && error.message) || PROBLEMS.unavailable);
      }
    } catch {
      setProblem(PROBLEMS.microphone);
    }
    setStarting(false);
  }

  const button = { starting, problem, onStart: () => void start() };
  return call ? (
    <CallScreen key={call.call_id} call={call} {...button} />
  ) : (
    <Start {...button} />
  );
}
