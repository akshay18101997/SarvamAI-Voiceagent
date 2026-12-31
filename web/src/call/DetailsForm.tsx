import { type SubmitEvent, useEffect, useRef, useState } from "react";
import type { Details } from "../types";
import { DetailField } from "./DetailField";
import { useTypedDetails } from "./useTypedDetails";

const FIELDS = [
  ["full_name", "Full name", "text"],
  ["mobile", "Mobile", "tel"],
  ["email", "Email, if you're applying", "email"],
] as const;

interface Props {
  callId: string;
  details: Details | null;
  onClose: () => void;
}

/** Where a customer types their details. What they typed stays after a mistake. */
export function DetailsForm({ callId, details, onClose }: Readonly<Props>) {
  const form = useRef<HTMLFormElement>(null);
  const [typed, setTyped] = useState(
    details ?? { full_name: "", mobile: "", email: null },
  );
  const { problems, sending, send, onTyping } = useTypedDetails(callId);
  const focusOn = (name: string) =>
    form.current?.querySelector<HTMLElement>(`[name="${name}"]`)?.focus();

  useEffect(() => {
    focusOn("full_name");
  }, []);

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (sending) return;
    const wrong = await send(typed);
    if (wrong) focusOn(wrong);
    else onClose();
  }

  return (
    <form ref={form} noValidate onSubmit={(event) => void submit(event)}>
      <p className="note">This is a demo. Please use fictitious details.</p>
      {FIELDS.map(([name, label, type]) => (
        <DetailField
          key={name}
          name={name}
          label={label}
          type={type}
          value={typed[name] ?? ""}
          problem={problems[name]}
          onType={(value) => {
            setTyped({ ...typed, [name]: value });
            onTyping();
          }}
        />
      ))}
      {problems.form && <p role="alert">{problems.form}</p>}
      <div className="controls">
        <button aria-disabled={sending}>Send to Lakshmi</button>
        <button type="button" className="quiet" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}
