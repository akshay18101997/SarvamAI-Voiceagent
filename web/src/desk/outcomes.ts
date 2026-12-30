import { length } from "../shared/format";
import type { CallSummary } from "../types";

const OUTCOMES: Record<string, string> = {
  application: "Application received",
  callback: "Callback booked",
  not_interested: "Not interested",
  not_eligible: "Not eligible",
  question_answered: "Question answered",
  stopped: "Lakshmi stopped selling",
  broke_down: "Call broke down",
  no_outcome: "No outcome",
};

export function howItEnded({ status, started_at, outcome }: CallSummary) {
  if (status === "waiting") return "Waiting for Lakshmi";
  if (status === "in_progress") return "Still going";
  if (!started_at) return "Never started";
  return OUTCOMES[outcome ?? "no_outcome"] ?? "No outcome";
}

export function howLong({ started_at, ended_at }: CallSummary) {
  if (!started_at) return "None";
  return ended_at ? length(started_at, ended_at) : "Still going";
}
