const time = (options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Kolkata", ...options });

const SHORT = time({
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
const DAY = time({
  weekday: "long",
  month: "long",
  day: "numeric",
  year: "numeric",
});
const CLOCK = time({ hour: "numeric", minute: "2-digit" });

export function rupees(amount: number) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: Number.isInteger(amount) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function count(amount: number) {
  return amount.toLocaleString("en-IN");
}

export function percent(rate: number) {
  return `${String(rate)}%`;
}

export function plural(amount: number, word: string) {
  return `${count(amount)} ${word}${amount === 1 ? "" : "s"}`;
}

export function shortTime(at: string) {
  return SHORT.format(new Date(at));
}

export function clock(at: string) {
  return CLOCK.format(new Date(at));
}

export function fullTime(at: string) {
  return `${DAY.format(new Date(at))} at ${clock(at)} India time`;
}

export function length(from: string, to: string) {
  const seconds = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  const rest = String(seconds % 60).padStart(2, "0");
  return `${String(Math.floor(seconds / 60))}:${rest}`;
}
