import type { Bank, Card } from "./api";
import { Figures } from "./Figures";
import { percent, plural } from "./format";
import { feeTerms, rewardTerms } from "./terms";

export function CardPanel({
  card,
  bank,
}: Readonly<{ card: Card; bank: Bank }>) {
  const rewards = rewardTerms(card, bank);
  return (
    <section className="panel card" aria-labelledby="card-name">
      <h2 id="card-name">{card.name}</h2>
      <Figures card={card} bank={bank} />
      <p>{card.in_short}</p>
      <ul>
        {rewards && <li>{rewards}</li>}
        <li>{feeTerms(card)}</li>
        <li>
          You pay interest if you don&rsquo;t pay your full bill on time.
          It&rsquo;s {percent(card.monthly_interest_percent)} a month.
        </li>
        <li>
          Spending in another currency adds a fee of{" "}
          {percent(card.foreign_currency_fee_percent)}.
        </li>
        {card.balance_transfer && (
          <li>
            Moving a balance from another bank costs{" "}
            {percent(card.balance_transfer.fee_percent)} of it, then has no
            interest for{" "}
            {plural(card.balance_transfer.interest_free_months, "month")}.
          </li>
        )}
        {card.benefits.map((benefit) => (
          <li key={benefit}>{benefit}</li>
        ))}
      </ul>
      <p className="note">
        We add {percent(bank.gst_percent)} GST to every fee and to the interest.
      </p>
    </section>
  );
}
