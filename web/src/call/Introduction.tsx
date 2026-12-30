import { NOBODY } from "./terms";

/** What Lakshmi does, and what to know before talking to her. */
export function Introduction() {
  return (
    <>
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
    </>
  );
}
