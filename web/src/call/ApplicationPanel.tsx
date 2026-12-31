import { plural } from "../shared/format";
import type { Application, Bank, Card } from "../types";
import { DetailPairs } from "./DetailPairs";
import { NOBODY } from "./terms";

interface Props {
  application: Application;
  card: Card;
  bank: Bank;
}

/** A saved application, with its reference and what happens next. */
export function ApplicationPanel({ application, card, bank }: Readonly<Props>) {
  const days = plural(bank.applications.decision_working_days, "working day");
  return (
    <section className="panel" aria-labelledby="application-title">
      <h2 id="application-title">Application received</h2>
      <p className="reference">{application.reference}</p>
      <p>
        You asked for the {card.name} card. The bank hasn&rsquo;t decided yet.
      </p>
      <DetailPairs details={application} />
      <h3>What happens next</h3>
      <ol className="steps">
        <li>Our team sends you a secure link. {NOBODY}</li>
        <li>
          Read the Key Fact Statement, then add your PAN and your Aadhaar there,
          with your salary slips, or your income tax returns if you&rsquo;re
          self employed. Never give them on a call.
        </li>
        <li>
          The bank usually decides within {days} of getting your documents. If
          it says no, it sends you the reasons in writing.
        </li>
      </ol>
    </section>
  );
}
