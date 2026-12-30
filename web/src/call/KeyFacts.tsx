import { percent } from "../shared/format";
import { Mono, Pairs } from "../shared/Pairs";
import type { CallView } from "../types";
import { Figures } from "./Figures";
import { keyFacts } from "./keyFactRows";

/** The one-page Key Fact Statement for the card that was applied for. */
export function KeyFacts({ view }: Readonly<{ view: CallView }>) {
  const { application, application_card: card, bank } = view;
  if (!application || !card) return null;
  return (
    <section className="panel key-facts" aria-labelledby="key-facts-title">
      <h2 id="key-facts-title">Key Fact Statement: {card.name}</h2>
      <p>
        For application <Mono text={application.reference} />. We add{" "}
        {percent(bank.gst_percent)} GST to every fee and to the interest.
      </p>
      <Figures card={card} bank={bank} />
      <Pairs pairs={keyFacts(card, bank)} />
      <p className="note">{bank.name}</p>
      <button
        className="quiet"
        onClick={() => {
          window.print();
        }}
      >
        Print this page
      </button>
    </section>
  );
}
