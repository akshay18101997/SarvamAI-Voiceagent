import { useState } from "react";
import { ask, Refused } from "../api";
import type { Details } from "../types";
import { DETAIL_PROBLEMS, PROBLEMS } from "./problems";
import { useTellLakshmi } from "./useTellLakshmi";

type Field = keyof Details;
type Problems = Partial<Record<Field | "form", string>>;

function whatsWrong(error: unknown): Problems {
  if (!(error instanceof Refused) || error.status >= 500)
    return { form: PROBLEMS.notSent };
  if (error.fields.length === 0) return { form: error.message };
  return Object.fromEntries(
    error.fields.map((field) => [field, DETAIL_PROBLEMS[field as Field]]),
  );
}

/** Send what the customer types to the backend, then tell Lakshmi there's something new. */
export function useTypedDetails(callId: string) {
  const [problems, setProblems] = useState<Problems>({});
  const [sending, setSending] = useState(false);
  const { tellTyped, onTyping } = useTellLakshmi();

  /** Return the first thing that's wrong, or nothing once Lakshmi knows. */
  async function send(details: Details) {
    setSending(true);
    let wrong: Problems = {};
    const email = (details.email ?? "").trim();
    try {
      await ask(`/api/calls/${callId}/typed-details`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...details,
          email: email === "" ? null : email,
        }),
      });
      if (!(await tellTyped())) wrong = { form: PROBLEMS.notTold };
    } catch (error) {
      wrong = whatsWrong(error);
    }
    setProblems(wrong);
    setSending(false);
    return Object.keys(wrong)[0];
  }

  return { problems, sending, send, onTyping };
}
