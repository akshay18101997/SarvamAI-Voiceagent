import { clock, plural, rupees } from "../shared/format";
import { Pairs } from "../shared/Pairs";
import type { CallRecord, EligibilityCheck } from "../types";

const yesOrNo = (answer: boolean) => (answer ? "Yes" : "No");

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
  const work =
    customer.employment === "salaried" ? "Employed" : "Self employed";
  return (
    <>
      <h3>What the customer said at {clock(check.checked_at)}</h3>
      <Pairs
        pairs={[
          ["Age", String(customer.age)],
          ["Lives in India", yesOrNo(customer.lives_in_india)],
          ["Has a PAN and an Aadhaar", yesOrNo(customer.has_pan_and_aadhaar)],
          ["Work", `${work} for ${plural(customer.months_in_work, "month")}`],
          ["Monthly income", rupees(customer.monthly_income)],
          ["Monthly loans and cards", rupees(customer.monthly_debt_payments)],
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
