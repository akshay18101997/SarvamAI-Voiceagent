import type { CallSummary } from "../api";
import { shortTime } from "../format";
import { Mono } from "../Pairs";
import { Title } from "../Title";
import { howItEnded, howLong } from "./outcomes";
import { useDesk } from "./useDesk";

const COLUMNS = ["Time", "How it ended", "Card", "Reference", "Length"];

function cells(call: CallSummary) {
  return [
    shortTime(call.created_at),
    howItEnded(call),
    call.card ?? "None",
    <Mono text={call.references.join("\n") || "None"} />,
    howLong(call),
  ];
}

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
              {[...COLUMNS, "File"].map((name) => (
                <th key={name} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {calls.map((call) => (
              <tr key={call.call_id}>
                {cells(call).map((cell, place) => (
                  <td key={COLUMNS[place]} data-label={COLUMNS[place]}>
                    {cell}
                  </td>
                ))}
                <td>
                  <a
                    className="button"
                    href={`#/desk/calls/${call.call_id}`}
                    aria-label={`Open file, ${shortTime(call.created_at)}`}
                  >
                    Open file
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
