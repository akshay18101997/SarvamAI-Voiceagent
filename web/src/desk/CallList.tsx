import type { CallSummary } from "../api";
import { shortTime } from "../format";
import { Title } from "../Title";
import { howItEnded, howLong } from "./outcomes";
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
      {calls && calls.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Time</th>
              <th scope="col">How it ended</th>
              <th scope="col">Card</th>
              <th scope="col">Reference</th>
              <th scope="col">Length</th>
            </tr>
          </thead>
          <tbody>
            {calls.map((call) => (
              <tr key={call.call_id}>
                <td>
                  <a href={`#/desk/calls/${call.call_id}`}>
                    {shortTime(call.created_at)}
                  </a>
                </td>
                <td>{howItEnded(call)}</td>
                <td>{call.card ?? "None"}</td>
                <td className="mono">{call.references.join(" ") || "None"}</td>
                <td>{howLong(call)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
