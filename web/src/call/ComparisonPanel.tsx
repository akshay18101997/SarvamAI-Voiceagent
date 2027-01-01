import { onlyDay, percent, rupees } from "../shared/format";
import type { Bank, CallView, CardValue, Comparison } from "../types";

const inFull = (amount: number) => rupees(Math.round(amount));
const fee = (amount: number) => (amount ? inFull(-amount) : "None");

const EARNS = ["Earns", (card: CardValue) => inFull(card.earned)] as const;
const ANNUAL_FEE = [
  "Annual fee",
  (card: CardValue) => (card.fee_waived ? "Waived" : fee(card.annual_fee)),
] as const;
const FEE_ABROAD = [
  "Foreign currency fee",
  (card: CardValue) => fee(card.fee_abroad),
] as const;

function assumptions({ spent, spent_abroad, cards }: Comparison, bank: Bank) {
  const abroad = spent_abroad ? `, ${inFull(spent_abroad)} of it abroad` : "";
  const miles = cards.some((card) => card.miles)
    ? " Miles are only worth this on travel booked with us."
    : "";
  return `These are estimates for a year of spending ${inFull(spent)}${abroad}, if you pay every bill in full. Fees include ${percent(bank.gst_percent)} GST.${miles} Welcome offers aren't counted.`;
}

function rateUsed({ currency_abroad, rupees_to_one }: Comparison, at: string) {
  const currency = new Intl.DisplayNames("en", { type: "currency" });
  return `1 ${currency.of(currency_abroad) ?? currency_abroad} was ${rupees(rupees_to_one)} on ${onlyDay(at)}. The rate on the day you pay will differ.`;
}

function notAvailable(names: string[]) {
  const either = new Intl.ListFormat("en", { type: "disjunction" });
  return `You can't have ${either.format(names)} at the moment.`;
}

/**
 * A year with each of two cards, on what the customer says they spend. The Key Fact
 * Statement takes its place once they've applied.
 */
export function ComparisonPanel({ view }: Readonly<{ view: CallView }>) {
  const { comparison, application, bank } = view;
  if (!comparison || application) return null;
  const { cards, spent_abroad, rate_from, not_available } = comparison;
  const rows = [EARNS, ANNUAL_FEE, ...(spent_abroad ? [FEE_ABROAD] : [])];
  return (
    <section className="panel" aria-labelledby="comparison-title">
      <h2 id="comparison-title">Your year with each card</h2>
      {not_available.length > 0 && <p>{notAvailable(not_available)}</p>}
      <table className="sums">
        <thead>
          <tr>
            <td />
            {cards.map(({ card_id, name }) => (
              <th key={card_id} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, say]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {cards.map((card) => (
                <td key={card.card_id}>{say(card)}</td>
              ))}
            </tr>
          ))}
          <tr>
            <th scope="row">What&rsquo;s left</th>
            {cards.map((card) => (
              <td key={card.card_id}>{inFull(card.left)}</td>
            ))}
          </tr>
        </tbody>
      </table>
      <p className="note">{assumptions(comparison, bank)}</p>
      {rate_from && <p className="note">{rateUsed(comparison, rate_from)}</p>}
    </section>
  );
}
