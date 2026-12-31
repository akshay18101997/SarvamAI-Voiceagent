const inIndia = (locale: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat(locale, { timeZone: "Asia/Kolkata", ...options });

const WEEKDAY = inIndia("en-GB", { weekday: "long" });
const DAY = inIndia("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
});
const SHORT_DAY = inIndia("en-GB", { day: "numeric", month: "short" });
const CLOCK = inIndia("en-US", { hour: "numeric", minute: "2-digit" });

export function rupees(amount: number) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: Number.isInteger(amount) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

function count(amount: number) {
  return amount.toLocaleString("en-IN");
}

export function percent(rate: number) {
  return `${String(rate)}%`;
}

export function plural(amount: number, word: string) {
  return `${count(amount)} ${word}${amount === 1 ? "" : "s"}`;
}

/** Turn the amounts in a sentence written for the voice into figures. */
export function inFigures(spoken: string) {
  return spoken
    .replace(
      /\b(\d{1,2}) lakh(?: (\d{1,2}) thousand)?/g,
      (_, lakh: string, thousand = "0") =>
        count(Number(lakh) * 100_000 + Number(thousand) * 1000),
    )
    .replace(/\b([\d,]{1,12}) rupees/g, (_, amount: string) =>
      rupees(Number(amount.replaceAll(",", ""))),
    );
}

export function shortTime(at: string) {
  return `${SHORT_DAY.format(new Date(at))}, ${clock(at)}`;
}

export function onlyDay(at: string) {
  return DAY.format(new Date(at));
}

export function clock(at: string) {
  return CLOCK.format(new Date(at));
}

export function fullTime(at: string) {
  const day = new Date(at);
  return `${WEEKDAY.format(day)}, ${onlyDay(at)}, ${clock(at)}`;
}

export function length(from: string, to: string) {
  const seconds = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  const rest = String(seconds % 60).padStart(2, "0");
  return `${String(Math.floor(seconds / 60))}:${rest}`;
}
