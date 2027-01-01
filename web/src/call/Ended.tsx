import { Title } from "../shared/Title";
import type { CallView } from "../types";
import { CallButton, type Starting } from "./CallButton";
import { ComparisonPanel } from "./ComparisonPanel";
import { KeyFacts } from "./KeyFacts";
import { SavedPanels } from "./SavedPanels";

interface Props extends Starting {
  view: CallView;
  stopped: string;
}

/** What the caller is left with once a call is over. */
export function Ended({
  view,
  stopped,
  starting,
  problem,
  onStart,
}: Readonly<Props>) {
  const nothingSaved = !view.application && !view.callback;
  const alert = problem || stopped;
  return (
    <div className="ended">
      <section className="panel">
        <Title>Your call has ended</Title>
        {alert && <p role="alert">{alert}</p>}
        {nothingSaved && (
          <p>
            {view.status === "ended"
              ? "You haven't applied for a card or booked a call from a person. You're welcome to talk to Lakshmi again."
              : "We're saving the end of your call."}
          </p>
        )}
        <CallButton
          label="Start another call"
          starting={starting}
          onStart={onStart}
        />
      </section>
      <SavedPanels view={view} />
      <ComparisonPanel view={view} />
      <KeyFacts view={view} />
    </div>
  );
}
