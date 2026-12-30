import { Mono, type Pair, Pairs } from "../shared/Pairs";
import type { Details } from "../types";

/** A customer's name, mobile and email. */
export function DetailPairs({ details }: Readonly<{ details: Details }>) {
  const { full_name, mobile, email } = details;
  const pairs: Pair[] = [
    ["Name", full_name],
    ["Mobile", <Mono text={mobile} />],
  ];
  if (email) pairs.push(["Email", <Mono text={email} />]);
  return <Pairs pairs={pairs} />;
}
