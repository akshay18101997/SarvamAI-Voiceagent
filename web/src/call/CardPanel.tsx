import { percent } from "../shared/format";
import type { Bank, Card } from "../types";
import { CardTerms } from "./CardTerms";
import { Figures } from "./Figures";

/** The card Lakshmi is talking about. */
export function CardPanel({
  card,
  bank,
}: Readonly<{ card: Card; bank: Bank }>) {
  return (
    <section className="panel card" aria-labelledby="card-name">
      <h2 id="card-name">{card.name}</h2>
      <Figures card={card} bank={bank} />
      <p>{card.in_short}</p>
      <CardTerms card={card} bank={bank} />
      <p className="note">
        We add {percent(bank.gst_percent)} GST to every fee and to the interest.
      </p>
    </section>
  );
}
