import { type SubmitEvent, useState } from "react";
import { Refused } from "../api";
import { Title } from "../shared/Title";
import { readDesk, UNAVAILABLE } from "./useDesk";

function whyNot(error: unknown) {
  const { status, message } =
    error instanceof Refused ? error : { status: 0, message: "" };
  if (status === 401)
    return "That isn't the team's passcode. Check it and try again.";
  return (status === 429 && message) || UNAVAILABLE;
}

interface Props {
  onOpen: (passcode: string) => void;
}

export function PasscodeForm({ onOpen }: Readonly<Props>) {
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState("");

  async function open(event: SubmitEvent) {
    event.preventDefault();
    setProblem("");
    try {
      await readDesk("calls", typed);
      onOpen(typed);
    } catch (error) {
      setProblem(whyNot(error));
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
