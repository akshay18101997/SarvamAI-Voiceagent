import type {
  Application,
  Callback,
  CallRecord,
  EligibilityCheck,
} from "../api";
import { clock, fullTime, plural, rupees } from "../format";
import { Mono, Pairs } from "../Pairs";
import { Title } from "../Title";
import { howItEnded, howLong } from "./outcomes";
import { useDesk } from "./useDesk";

interface Props {
  callId: string;
  passcode: string;
}

export function CallRecordPage({ callId, passcode }: Readonly<Props>) {
  const { data: call, problem } = useDesk<CallRecord>(
    `calls/${callId}`,
    passcode,
  );
  if (problem) return <p role="alert">{problem}</p>;
  if (!call) return <p>Opening the call</p>;
  return (
    <>
      <section className="panel">
        <Title>{fullTime(call.created_at)}</Title>
        <p className="note">Times are India time.</p>
        <Pairs
          pairs={[
            ["How it ended", howItEnded(call)],
            ["Card", call.card ?? "None"],
            ["Reference", <Mono text={call.references.join(" ") || "None"} />],
            ["Length", howLong(call)],
            ["Reply times", replyTimes(call)],
          ]}
        />
      </section>
      {call.application && (
        <Applied application={call.application} names={call.card_names} />
      )}
      {call.callback && <Booked callback={call.callback} />}
      <Checks call={call} />
      <section className="panel" aria-labelledby="said-title">
        <h2 id="said-title">Conversation</h2>
        {call.turns.length === 0 && (
          <p>
            {call.status === "ended"
              ? "The call ended before Lakshmi or the customer said anything, so there are no words to show."
              : "Nothing has been said yet."}
          </p>
        )}
        <ol className="said">
          {call.turns.map((turn, place) => (
            <li
              key={`${turn.said_at} ${String(place)}`}
              className={turn.speaker === "lakshmi" ? "hers" : "yours"}
            >
              <b>{turn.speaker === "lakshmi" ? "Lakshmi" : "Customer"}</b>{" "}
              <span className="note">
                {clock(turn.said_at)}
                {turn.wait_seconds !== null &&
                  `, replied in ${turn.wait_seconds.toFixed(1)} s`}
              </span>
              <p>{turn.text}</p>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

function replyTimes({ turns }: CallRecord) {
  const waits = turns
    .flatMap(({ wait_seconds }) => wait_seconds ?? [])
    .sort((a, b) => a - b);
  const middle = waits.at(Math.floor((waits.length - 1) / 2));
  const upper = waits.at(Math.ceil((waits.length - 1) / 2));
  const slowest = waits.at(-1);
  if (middle === undefined || upper === undefined || slowest === undefined)
    return "None measured";
  const median = (middle + upper) / 2;
  return `Median ${median.toFixed(1)} s, slowest ${slowest.toFixed(1)} s`;
}

interface AppliedProps {
  application: Application;
  names: Record<string, string>;
}

function Applied({ application, names }: Readonly<AppliedProps>) {
  return (
    <section className="panel" aria-labelledby="application-title">
      <h2 id="application-title">Application received</h2>
      <Pairs
        pairs={[
          ["Reference", <Mono text={application.reference} />],
          ["Card", names[application.card_id] ?? application.card_id],
          ["Name", application.full_name],
          ["Mobile", <Mono text={application.mobile} />],
          ["Email", <Mono text={application.email} />],
          ["Words of consent", `“${application.consent_words}”`],
          ["Said yes on", fullTime(application.consented_at)],
        ]}
      />
    </section>
  );
}

function Booked({ callback }: Readonly<{ callback: Callback }>) {
  return (
    <section className="panel" aria-labelledby="callback-title">
      <h2 id="callback-title">Callback booked</h2>
      <Pairs
        pairs={[
          ["Reference", <Mono text={callback.reference} />],
          ["Booked for", fullTime(callback.starts_at)],
          ["Name", callback.full_name],
          ["Mobile", <Mono text={callback.mobile} />],
          ["About", callback.topic],
          ["Words of consent", `“${callback.consent_words}”`],
          ["Said yes on", fullTime(callback.consented_at)],
        ]}
      />
    </section>
  );
}

const yesOrNo = (answer: boolean) => (answer ? "Yes" : "No");

function Checks({ call }: Readonly<{ call: CallRecord }>) {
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
