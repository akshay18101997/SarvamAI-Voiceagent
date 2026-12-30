import { fullTime } from "../shared/format";
import { Mono } from "../shared/Pairs";
import type { Callback } from "../types";
import { NOBODY } from "./terms";

/** A booked callback, with its reference and what happens next. */
export function CallbackPanel({ callback }: Readonly<{ callback: Callback }>) {
  return (
    <section className="panel" aria-labelledby="callback-title">
      <h2 id="callback-title">Callback booked</h2>
      <p className="reference">{callback.reference}</p>
      <h3>What happens next</h3>
      <p>
        A person from our cards team will call {callback.full_name} on{" "}
        <Mono text={callback.mobile} /> on {fullTime(callback.starts_at)}, India
        time. {NOBODY}
      </p>
    </section>
  );
}
