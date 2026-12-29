import type { CallView, Details } from "./api";
import { fullTime, plural } from "./format";
import { Mono, type Pair, Pairs } from "./Pairs";
import { NOBODY } from "./terms";

function DetailPairs({ details }: Readonly<{ details: Details }>) {
  const { full_name, mobile, email } = details;
  const pairs: Pair[] = [
    ["Name", full_name],
    ["Mobile", <Mono text={mobile} />],
  ];
  if (email) pairs.push(["Email", <Mono text={email} />]);
  return <Pairs pairs={pairs} />;
}

/** The details Lakshmi has taken down, so a mistake is easy to spot. */
export function DetailsPanel({ details }: Readonly<{ details: Details }>) {
  return (
    <section className="panel" aria-labelledby="details-title">
      <h2 id="details-title">Your details</h2>
      <DetailPairs details={details} />
      <p className="note">Is something wrong? Tell Lakshmi.</p>
    </section>
  );
}

/** What's been saved, with its reference and what happens next. */
export function SavedPanels({ view }: Readonly<{ view: CallView }>) {
  const { application, application_card: card, callback, bank } = view;
  const days = plural(bank.applications.decision_working_days, "working day");
  return (
    <>
      {application && card && (
        <section className="panel" aria-labelledby="application-title">
          <h2 id="application-title">Application received</h2>
          <p className="reference">{application.reference}</p>
          <p>
            You asked for the {card.name} card. The bank hasn&rsquo;t decided
            yet.
          </p>
          <DetailPairs details={application} />
          <h3>What happens next</h3>
          <ol className="steps">
            <li>Our team sends you a secure link. {NOBODY}</li>
            <li>
              Read the Key Fact Statement, then add your PAN, your Aadhaar and
              your proof of income there. Never give them on a call.
            </li>
            <li>
              The bank usually decides within {days} of getting your documents.
              If it says no, it sends you the reasons in writing.
            </li>
          </ol>
        </section>
      )}
      {callback && (
        <section className="panel" aria-labelledby="callback-title">
          <h2 id="callback-title">Callback booked</h2>
          <p className="reference">{callback.reference}</p>
          <h3>What happens next</h3>
          <p>
            A person from our cards team will call {callback.full_name} on{" "}
            <Mono text={callback.mobile} /> on {fullTime(callback.starts_at)},
            India time. {NOBODY}
          </p>
        </section>
      )}
    </>
  );
}
