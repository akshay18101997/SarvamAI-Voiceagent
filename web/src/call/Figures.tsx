import { percent, plural, rupees } from "../shared/format";
import type { Bank, Card } from "../types";

interface Figure {
  label: string;
  value: string;
  note?: string;
}

function figures(card: Card, bank: Bank): Figure[] {
  const gst = `plus ${percent(bank.gst_percent)} GST`;
  return [
    {
      label: "Annual fee",
      value: rupees(card.annual_fee),
      note: card.annual_fee ? gst : undefined,
    },
    {
      label: "Yearly interest",
      value: percent(card.yearly_interest_percent),
      note: gst,
    },
    ...card.rewards.rates.map((rate) =>
      "percent" in rate
        ? { label: rate.on, value: percent(rate.percent), note: "cashback" }
        : {
            label: rate.on,
            value: plural(rate.miles_per_rupee, "mile"),
            note: `for every ${rupees(1)}`,
          },
    ),
    ...(card.rewards.rates.length ? [] : [{ label: "Rewards", value: "None" }]),
  ];
}

/** The fee, the interest and the rewards, all the same size. */
export function Figures({ card, bank }: Readonly<{ card: Card; bank: Bank }>) {
  return (
    <dl className="figures">
      {figures(card, bank).map(({ label, value, note }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>
            <span className="figure">{value}</span>
            {note && <span className="note">{note}</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
