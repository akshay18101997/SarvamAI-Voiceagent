export interface Call {
  call_id: string;
  server_url: string;
  participant_token: string;
}

interface CashbackRate {
  on: string;
  percent: number;
}

interface MilesRate {
  on: string;
  miles_per_rupee: number;
}

export interface Card {
  card_id: string;
  name: string;
  in_short: string;
  annual_fee: number;
  annual_fee_waived_at_yearly_spend: number | null;
  monthly_interest_percent: number;
  yearly_interest_percent: number;
  yearly_interest_on_cash_percent: number;
  interest_per_1000_a_month: number;
  foreign_currency_fee_percent: number;
  rewards: {
    rates: (CashbackRate | MilesRate)[];
    min_monthly_spend: number;
    monthly_cap: number | null;
  };
  welcome_offer: string | null;
  benefits: string[];
  balance_transfer: {
    interest_free_months: number;
    fee_percent: number;
  } | null;
  free_additional_cards: number;
}

export interface Bank {
  name: string;
  email: string;
  gst_percent: number;
  applications: { decision_working_days: number; closure_working_days: number };
  shared_fees: {
    late_payment: number;
    late_payment_after_days: number;
    cash_withdrawal_percent: number;
    cash_withdrawal_minimum: number;
    replacement_card: number;
    extra_additional_card_a_year: number;
  };
  repayment: {
    interest_free_days: number;
    interest_on_cash_starts: string;
    minimum_payment_percent: number;
    minimum_payment_floor: number;
  };
  miles: { miles: number; worth: number; expire_after_years: number };
}

export interface Details {
  full_name: string;
  mobile: string;
  email: string | null;
}

interface Consent {
  reference: string;
  full_name: string;
  mobile: string;
  consent_words: string;
  consented_at: string;
}

export interface Application extends Consent {
  card_id: string;
  email: string;
}

export interface Callback extends Consent {
  starts_at: string;
  topic: string;
}

type Status = "waiting" | "in_progress" | "ended";

export interface CallView {
  status: Status;
  card: Card | null;
  details: Details | null;
  application: Application | null;
  application_card: Card | null;
  callback: Callback | null;
  bank: Bank;
}

export interface CallSummary {
  call_id: string;
  status: Status;
  outcome: string | null;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  card: string | null;
  references: string[];
}

export interface Turn {
  speaker: "caller" | "lakshmi";
  text: string;
  wait_seconds: number | null;
  said_at: string;
}

export interface EligibilityCheck {
  customer: {
    age: number;
    lives_in_india: boolean;
    has_pan_and_aadhaar: boolean;
    employment: "salaried" | "self_employed";
    months_in_work: number;
    monthly_income: number;
    monthly_debt_payments: number;
  };
  result: { card_id: string; likely: boolean; reason: string | null }[];
  checked_at: string;
}

export interface CallRecord extends CallSummary {
  turns: Turn[];
  eligibility_checks: EligibilityCheck[];
  key_facts_read: { card_id: string; read_at: string }[];
  application: Application | null;
  callback: Callback | null;
  card_names: Record<string, string>;
}

/** An answer from the backend that isn't the one we asked for. */
export class Refused extends Error {
  constructor(
    readonly status: number,
    detail: string,
  ) {
    super(detail);
  }
}

export async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (response.ok) return (await response.json()) as T;
  const { detail } = (await response.json().catch(() => ({}))) as {
    detail?: string;
  };
  throw new Refused(response.status, detail ?? "");
}
