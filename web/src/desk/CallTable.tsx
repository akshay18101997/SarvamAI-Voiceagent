import { shortTime } from "../shared/format";
import { Mono } from "../shared/Pairs";
import type { CallSummary } from "../types";
import { howItEnded, howLong } from "./outcomes";

const COLUMNS = ["Time", "How it ended", "Card", "Reference", "Length"];

function HowItEnded({ call }: Readonly<{ call: CallSummary }>) {
  return (
    <>
      {howItEnded(call)}
      {call.figures_to_check.length > 0 && (
        <b className="mark">Check figures</b>
      )}
    </>
  );
}

function cells(call: CallSummary) {
  return [
    shortTime(call.created_at),
    <HowItEnded call={call} />,
    call.card ?? "None",
    <Mono text={call.references.join("\n") || "None"} />,
    howLong(call),
  ];
}

function CallRow({ call }: Readonly<{ call: CallSummary }>) {
  return (
    <tr>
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
  );
}

export function CallTable({ calls }: Readonly<{ calls: CallSummary[] }>) {
  return (
    <table className="calls">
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
          <CallRow key={call.call_id} call={call} />
        ))}
      </tbody>
    </table>
  );
}
