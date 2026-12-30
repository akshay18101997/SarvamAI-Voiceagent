import { Title } from "../shared/Title";
import type { CallSummary } from "../types";
import { CallTable } from "./CallTable";
import { useDesk } from "./useDesk";

export function CallList({ passcode }: Readonly<{ passcode: string }>) {
  const {
    data: calls,
    problem,
    read,
  } = useDesk<CallSummary[]>("calls", passcode);
  return (
    <section className="panel">
      <Title>Calls</Title>
      <div className="controls">
        <p className="note">Newest first. Times are India time.</p>
        <button className="quiet" onClick={() => void read()}>
          Refresh
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
      {calls?.length === 0 && (
        <p>
          There are no calls yet. When someone talks to Lakshmi, the call shows
          up here.
        </p>
      )}
      {calls && calls.length > 0 && <CallTable calls={calls} />}
    </section>
  );
}
