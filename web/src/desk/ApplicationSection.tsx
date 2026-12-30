import { fullTime } from "../shared/format";
import { Mono, Pairs } from "../shared/Pairs";
import type { Application } from "../types";

interface Props {
  application: Application;
  names: Record<string, string>;
}

/** The application saved on a call. */
export function ApplicationSection({ application, names }: Readonly<Props>) {
  return (
    <section className="panel" aria-labelledby="application-title">
      <h2 id="application-title">Application received</h2>
      <Pairs
        pairs={[
          ["Reference", <Mono text={application.reference} />],
          ["Card", names[application.card_id] ?? application.card_id],
          ["Name", application.full_name],
          ["Mobile", <Mono text={application.mobile} />],
          ["Email", <Mono text={application.email} />],
          ["Words of consent", `“${application.consent_words}”`],
          ["Said yes on", fullTime(application.consented_at)],
        ]}
      />
    </section>
  );
}
