import { percent, plural, rupees } from "../shared/format";
import type { Bank, Card } from "../types";

/** Goes wherever a page says that someone will call or send something. */
export const NOBODY = "This is a demo, so nobody will contact you.";

export function rewardTerms(card: Card, bank: Bank) {
  const { rates, min_monthly_spend, monthly_cap } = card.rewards;
  const terms = [];
  if (rates.some((rate) => "miles_per_rupee" in rate))
    terms.push(
      `${plural(bank.miles.miles, "mile")} take ${rupees(bank.miles.worth)} off travel booked with us. They expire ${plural(bank.miles.expire_after_years, "year")} after you earn them.`,
    );
  if (min_monthly_spend)
    terms.push(
      `The higher rates apply in a month when you spend ${rupees(min_monthly_spend)} or more. In a quieter month, everything earns ${percent(Math.min(...rates.map((rate) => ("percent" in rate ? rate.percent : 0))))}.`,
    );
  if (monthly_cap)
    terms.push(`You can earn up to ${rupees(monthly_cap)} a month.`);
  return terms.join(" ");
}

export function feeTerms(card: Card) {
  if (!card.annual_fee) return "There's no annual fee.";
  return card.annual_fee_waived_at_yearly_spend
    ? `We waive the annual fee in any year you spend ${rupees(card.annual_fee_waived_at_yearly_spend)}.`
    : "The annual fee applies every year.";
}
