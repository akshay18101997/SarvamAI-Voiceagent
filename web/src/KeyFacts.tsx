import type { CallView } from "./api";
import { Figures } from "./Figures";
import { inFigures, percent, plural, rupees } from "./format";
import { Mono, type Pair, Pairs } from "./Pairs";
import { feeTerms, NOBODY, rewardTerms } from "./terms";

/** The one-page Key Fact Statement for the card that was applied for. */
export function KeyFacts({ view }: Readonly<{ view: CallView }>) {
  const { application, application_card: card, bank } = view;
  if (!application || !card) return null;
  const { shared_fees: fees, repayment } = bank;
  const gst = percent(bank.gst_percent);
  const moving: Pair[] = card.balance_transfer
    ? [
        [
          "Moving a balance",
          `${percent(card.balance_transfer.fee_percent)} of the amount, then no interest for ${plural(card.balance_transfer.interest_free_months, "month")}.`,
        ],
      ]
    : [];
  const rows: Pair[] = [
    ["Annual fee", feeTerms(card)],
    [
      "Interest",
      `${percent(card.yearly_interest_percent)} a year, which is ${percent(card.monthly_interest_percent)} a month. That's ${rupees(card.interest_per_1000_a_month)} a month for every ${rupees(1000)} you owe.`,
    ],
    [
      "Interest-free period",
      `Up to ${plural(repayment.interest_free_days, "day")}. If you don't pay a bill in full, you lose it until you do, and interest runs from the date of each purchase.`,
    ],
    [
      "Minimum payment",
      `${percent(repayment.minimum_payment_percent)} of your balance, or ${rupees(repayment.minimum_payment_floor)} if that's higher.`,
    ],
    [
      "Late payment",
      `${rupees(fees.late_payment)}, only when a payment is more than ${plural(fees.late_payment_after_days, "day")} late.`,
    ],
    [
      "Cash withdrawal",
      `${percent(fees.cash_withdrawal_percent)} of the amount, or ${rupees(fees.cash_withdrawal_minimum)} if that's higher. Interest starts ${repayment.interest_on_cash_starts}, at ${percent(card.yearly_interest_on_cash_percent)} a year.`,
    ],
    [
      "Foreign currency",
      `${percent(card.foreign_currency_fee_percent)} of what you spend.`,
    ],
    ...moving,
    ["Replacement card", `${rupees(fees.replacement_card)}.`],
    [
      "Extra cards",
      `${plural(card.free_additional_cards, "card")} for your family free, then ${rupees(fees.extra_additional_card_a_year)} a year for each one more.`,
    ],
    ["Rewards", rewardTerms(card, bank) || "This card has no rewards."],
    [
      "Welcome offer",
      card.welcome_offer
        ? inFigures(card.welcome_offer)
        : "This card has no welcome offer.",
    ],
    [
      "Closing the card",
      `At any time. We do it within ${plural(bank.applications.closure_working_days, "working day")} once you've paid what you owe.`,
    ],
    [
      "Your application",
      "The bank decides every application, and no card is issued unless you agree to it. If the bank says no, it gives the reasons in writing.",
    ],
    ["Your details", "We share them only if you clearly agree."],
    [
      "Complaints",
      `Write to ${bank.email}, or ask Lakshmi to book you a call from a person on our team. ${NOBODY}`,
    ],
  ];

  return (
    <section className="panel key-facts" aria-labelledby="key-facts-title">
      <h2 id="key-facts-title">Key Fact Statement: {card.name}</h2>
      <p>
        For application <Mono text={application.reference} />. We add {gst} GST
        to every fee and to the interest.
      </p>
      <Figures card={card} bank={bank} />
      <Pairs pairs={rows} />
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
