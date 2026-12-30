import { useEffect, useRef, useState } from "react";
import type { Details } from "../types";
import { DetailPairs } from "./DetailPairs";
import { DetailsForm } from "./DetailsForm";

interface Props {
  callId: string;
  details: Details | null;
}

/** The details Lakshmi has taken down, and a way for the customer to type them. */
export function DetailsPanel({ callId, details }: Readonly<Props>) {
  const [typing, setTyping] = useState(false);
  const typeButton = useRef<HTMLButtonElement>(null);
  const wasTyping = useRef(false);

  // The form has gone, so the focus goes back to the button that opened it.
  useEffect(() => {
    if (wasTyping.current && !typing) typeButton.current?.focus();
    wasTyping.current = typing;
  }, [typing]);

  return (
    <section className="panel" aria-labelledby="details-title">
      <div className="controls">
        <h2 id="details-title">Your details</h2>
        {!typing && (
          <button
            ref={typeButton}
            className="quiet small"
            onClick={() => {
              setTyping(true);
            }}
          >
            Type them yourself
          </button>
        )}
      </div>
      {typing ? (
        <>
          {/* Lakshmi can change these while the form is open. */}
          {details && <DetailPairs details={details} />}
          <DetailsForm
            callId={callId}
            details={details}
            onClose={() => {
              setTyping(false);
            }}
          />
        </>
      ) : (
        <WhatLakshmiHas details={details} />
      )}
    </section>
  );
}

function WhatLakshmiHas({ details }: Readonly<{ details: Details | null }>) {
  if (!details) return <p className="note">Tell Lakshmi, or type them here.</p>;
  return (
    <>
      <DetailPairs details={details} />
      <p className="note">Is something wrong? Tell Lakshmi.</p>
    </>
  );
}
