import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { useState } from "react";
import { Conversation } from "./Conversation";

const DEMO =
  "Demo only. India Bharat Bank is a made-up bank, not connected to any real bank. Please don't give real personal details.";
const BUSY = "We can't take your call right now. Try again in a minute.";
const NO_MICROPHONE =
  "Lakshmi can't hear you. Allow the microphone and try again.";
const NOT_CONNECTED =
  "The call didn't connect. Check your internet and try again.";

interface Call {
  call_id: string;
  server_url: string;
  participant_token: string;
}

export function App() {
  const [call, setCall] = useState<Call>();
  const [problem, setProblem] = useState("");

  async function start() {
    setProblem("");
    const response = await fetch("/api/calls", { method: "POST" });
    if (response.ok) setCall((await response.json()) as Call);
    else setProblem(BUSY);
  }

  function end(reason = "") {
    setCall(undefined);
    setProblem((current) => current || reason);
  }

  return (
    <main>
      <p className="demo">{DEMO}</p>
      <p className="bank">India Bharat Bank</p>
      <h1>Find your credit card by talking to Lakshmi</h1>
      {call ? (
        <LiveKitRoom
          serverUrl={call.server_url}
          token={call.participant_token}
          audio
          onMediaDeviceFailure={() => {
            end(NO_MICROPHONE);
          }}
          onError={() => {
            end(NOT_CONNECTED);
          }}
          onDisconnected={() => {
            end();
          }}
        >
          <Conversation />
          <RoomAudioRenderer />
          <button
            onClick={() => {
              end();
            }}
          >
            End call
          </button>
        </LiveKitRoom>
      ) : (
        <>
          <p>
            Lakshmi is an AI assistant. Your browser will ask for your
            microphone.
          </p>
          <button onClick={() => void start()}>Start call</button>
        </>
      )}
      {problem && <p role="alert">{problem}</p>}
    </main>
  );
}
