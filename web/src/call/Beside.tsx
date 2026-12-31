import type { CallView } from "../types";
import { CardPanel } from "./CardPanel";
import { ComparisonPanel } from "./ComparisonPanel";
import { DetailsPanel } from "./DetailsPanel";
import { SavedPanels } from "./SavedPanels";

interface Props {
  callId: string;
  view?: CallView;
}

/** What goes beside the conversation. It's never empty, so the page keeps its shape. */
export function Beside({ callId, view }: Readonly<Props>) {
  const nothing =
    !view ||
    (!view.can_type_details &&
      [
        view.card,
        view.comparison,
        view.details,
        view.application,
        view.callback,
      ].every((item) => item === null));
  if (nothing)
    return (
      <p className="panel beside empty">
        When Lakshmi recommends a card, you&rsquo;ll see its costs and rewards
        here.
      </p>
    );
  const { card, comparison, details, can_type_details, application, bank } =
    view;
  // The Key Fact Statement has all of this for the card that was applied for.
  const inStatement = card?.card_id === application?.card_id;
  return (
    <div className="beside">
      <SavedPanels view={view} />
      {can_type_details && <DetailsPanel callId={callId} details={details} />}
      {comparison && !application && (
        <ComparisonPanel comparison={comparison} bank={bank} />
      )}
      {card && !inStatement && <CardPanel card={card} bank={bank} />}
    </div>
  );
}
