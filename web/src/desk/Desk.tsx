import { type SubmitEvent, useState } from "react";
import { Refused } from "../api";
import { Title } from "../Title";
import { CallList } from "./CallList";
import { CallRecordPage } from "./CallRecordPage";
import { InstructionsPage } from "./InstructionsPage";
import { readDesk, UNAVAILABLE } from "./useDesk";

/** The passcode stays in this page's memory, so closing or reloading it forgets it. */
export function Desk({ hash }: Readonly<{ hash: string }>) {
  const [passcode, setPasscode] = useState("");
  if (!passcode) return <Passcode onOpen={setPasscode} />;

  const [, , page, callId] = hash.split("/");
  return (
    <div className="desk">
      <nav aria-label="The team's pages">
        <a href="#/desk">Calls</a>
        <a href="#/desk/instructions">Lakshmi&rsquo;s instructions</a>
      </nav>
      {page === "instructions" && <InstructionsPage passcode={passcode} />}
      {page === "calls" && callId && (
        <CallRecordPage key={callId} callId={callId} passcode={passcode} />
      )}
      {!page && <CallList passcode={passcode} />}
    </div>
  );
}

interface PasscodeProps {
  onOpen: (passcode: string) => void;
}

function Passcode({ onOpen }: Readonly<PasscodeProps>) {
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState("");

  async function open(event: SubmitEvent) {
    event.preventDefault();
    setProblem("");
    try {
      await readDesk("calls", typed);
      onOpen(typed);
    } catch (error) {
      const status = error instanceof Refused ? error.status : 0;
      if (status === 401)
        setProblem("That isn't the team's passcode. Check it and try again.");
      else
        setProblem(
          (status === 429 && error instanceof Refused && error.message) ||
            UNAVAILABLE,
        );
    }
  }

  return (
    <section className="panel start">
      <Title>The cards team</Title>
      <p>
        These pages hold customers&rsquo; details. You&rsquo;ll need the
        passcode again if you close or reload this page.
      </p>
      <form onSubmit={(event) => void open(event)}>
        <label htmlFor="passcode">Passcode</label>
        <input
          id="passcode"
          type="password"
          autoComplete="off"
          required
          value={typed}
          onChange={(event) => {
            setTyped(event.target.value);
          }}
        />
        <button>Open</button>
      </form>
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}
