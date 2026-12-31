import { clock, plural, rupees } from "../shared/format";
import { Pairs } from "../shared/Pairs";
import type { CallRecord, EligibilityCheck } from "../types";

type Customer = EligibilityCheck["customer"];

const NOT_ASKED = "Not asked";
const yesOrNo = (answer: boolean) => (answer ? "Yes" : "No");

function shown<Answer>(answer: Answer | null, say: (answer: Answer) => string) {
  return answer === null ? NOT_ASKED : say(answer);
}

function work({ employment, months_in_work: months }: Customer) {
  if (employment === null) return NOT_ASKED;
  const kind = employment === "salaried" ? "Employed" : "Self employed";
  return months === null ? kind : `${kind} for ${plural(months, "month")}`;
}

/** The eligibility checks on a call, and the key facts that were heard. */
export function ChecksSection({ call }: Readonly<{ call: CallRecord }>) {
  const { eligibility_checks: checks, key_facts_read: heard } = call;
  const name = (cardId: string) => call.card_names[cardId] ?? cardId;
  return (
    <section className="panel" aria-labelledby="checks-title">
      <h2 id="checks-title">Eligibility check</h2>
      {checks.length === 0 && <p>There was no check on this call.</p>}
      {checks.map((check) => (
        <Check key={check.checked_at} check={check} name={name} />
      ))}
      <h3>Key facts read right through</h3>
      <p>
        {heard
          .map(
            ({ card_id, read_at }) => `${name(card_id)} at ${clock(read_at)}`,
          )
          .join(", ") || "None"}
      </p>
    </section>
  );
}

interface CheckProps {
  check: EligibilityCheck;
  name: (cardId: string) => string;
}

function Check({ check, name }: Readonly<CheckProps>) {
  const { customer, result } = check;
  return (
    <>
      <h3>What the customer said at {clock(check.checked_at)}</h3>
      <Pairs
        pairs={[
          ["Age", shown(customer.age, String)],
          ["Lives in India", shown(customer.lives_in_india, yesOrNo)],
          [
            "Has a PAN and an Aadhaar",
            shown(customer.has_pan_and_aadhaar, yesOrNo),
          ],
          ["Work", work(customer)],
          ["Monthly income", shown(customer.monthly_income, rupees)],
          [
            "Monthly loans and cards",
            shown(customer.monthly_debt_payments, rupees),
          ],
        ]}
      />
      <h3>Cards</h3>
      <Pairs
        pairs={result.map(({ card_id, likely, reason }) => [
          name(card_id),
          likely ? "Likely" : `Not at the moment. ${reason ?? ""}`,
        ])}
      />
    </>
  );
}
