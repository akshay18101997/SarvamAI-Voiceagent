import { useState } from "react";
import { CallList } from "./CallList";
import { CallRecordPage } from "./CallRecordPage";
import { InstructionsPage } from "./InstructionsPage";
import { PasscodeForm } from "./PasscodeForm";

/** The passcode stays in this page's memory, so closing or reloading it forgets it. */
export function Desk({ hash }: Readonly<{ hash: string }>) {
  const [passcode, setPasscode] = useState("");
  if (!passcode) return <PasscodeForm onOpen={setPasscode} />;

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
