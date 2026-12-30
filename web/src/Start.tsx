import { useEffect, useRef, useState } from "react";
import { CallButton, type Starting } from "./CallButton";
import { PROBLEMS } from "./problems";
import { NOBODY } from "./terms";

export function Start({ starting, problem, onStart }: Readonly<Starting>) {
  const [understood, setUnderstood] = useState(false);
  const [reminded, setReminded] = useState(false);
  const alert = useRef<HTMLParagraphElement>(null);
  const message = reminded ? PROBLEMS.notTicked : problem;
  useEffect(() => {
    if (message) alert.current?.scrollIntoView({ block: "nearest" });
  }, [message]);

  return (
    <section className="panel start">
      <h1>Find your credit card by talking to Lakshmi</h1>
      <p className="tagline">
        Tell her how you spend, and she&rsquo;ll say which card suits you.
      </p>
      <h2>What she can help with</h2>
      <ul>
        <li>Finding the card that suits you, or saying so if none does</li>
        <li>What a card costs and what it gives back</li>
        <li>Which cards you&rsquo;re likely to get</li>
        <li>
          Starting an application, or booking a call from a person. {NOBODY}
        </li>
      </ul>
      <h2>Before you start</h2>
      <ul>
        <li>Lakshmi is an AI assistant, not a person.</li>
        <li>
          What you both say is written down and kept for up to 7 days. The sound
          isn&rsquo;t.
        </li>
        <li>Your browser will ask to use your microphone.</li>
      </ul>
      <label className="tick">
        <input
          type="checkbox"
          checked={understood}
          onChange={(event) => {
            setUnderstood(event.target.checked);
            setReminded(false);
          }}
        />
        I understand this is a demo and not a real bank
      </label>
      <CallButton
        label="Start call"
        ready={understood}
        starting={starting}
        onStart={
          understood
            ? onStart
            : () => {
                setReminded(true);
              }
        }
      />
      {message && (
        <p role="alert" ref={alert}>
          {message}
        </p>
      )}
    </section>
  );
}
