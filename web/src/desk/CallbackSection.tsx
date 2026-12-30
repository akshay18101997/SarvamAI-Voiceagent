import { fullTime } from "../shared/format";
import { Mono, Pairs } from "../shared/Pairs";
import type { Callback } from "../types";

/** The callback booked on a call. */
export function CallbackSection({
  callback,
}: Readonly<{ callback: Callback }>) {
  return (
    <section className="panel" aria-labelledby="callback-title">
      <h2 id="callback-title">Callback booked</h2>
      <Pairs
        pairs={[
          ["Reference", <Mono text={callback.reference} />],
          ["Booked for", fullTime(callback.starts_at)],
          ["Name", callback.full_name],
          ["Mobile", <Mono text={callback.mobile} />],
          ["About", callback.topic],
          ["Words of consent", `“${callback.consent_words}”`],
          ["Said yes on", fullTime(callback.consented_at)],
        ]}
      />
    </section>
  );
}
