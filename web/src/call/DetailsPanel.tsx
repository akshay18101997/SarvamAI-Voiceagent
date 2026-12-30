import type { Details } from "../types";
import { DetailPairs } from "./DetailPairs";

/** The details Lakshmi has taken down, so a mistake is easy to spot. */
export function DetailsPanel({ details }: Readonly<{ details: Details }>) {
  return (
    <section className="panel" aria-labelledby="details-title">
      <h2 id="details-title">Your details</h2>
      <DetailPairs details={details} />
      <p className="note">Is something wrong? Tell Lakshmi.</p>
    </section>
  );
}
