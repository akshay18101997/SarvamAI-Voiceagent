import { useEffect, useRef, useState } from "react";
import { CallButton, type Starting } from "./CallButton";
import { DemoTick } from "./DemoTick";
import { Introduction } from "./Introduction";
import { PROBLEMS } from "./problems";

/** The page before a call. */
export function Start({ starting, problem, onStart }: Readonly<Starting>) {
  const [understood, setUnderstood] = useState(false);
  const [reminded, setReminded] = useState(false);
  const alert = useRef<HTMLParagraphElement>(null);
  const message = reminded ? PROBLEMS.notTicked : problem;
  useEffect(() => {
    if (message) alert.current?.scrollIntoView({ block: "nearest" });
  }, [message]);

  function tick(ticked: boolean) {
    setUnderstood(ticked);
    setReminded(false);
  }
  function remind() {
    setReminded(true);
  }

  return (
    <section className="panel start">
      <Introduction />
      <DemoTick ticked={understood} onTick={tick} />
      <CallButton
        label="Start call"
        ready={understood}
        starting={starting}
        onStart={understood ? onStart : remind}
      />
      {message && (
        <p role="alert" ref={alert}>
          {message}
        </p>
      )}
    </section>
  );
}
