import type { CallView } from "../types";
import { CardPanel } from "./CardPanel";
import { DetailsPanel } from "./DetailsPanel";
import { SavedPanels } from "./SavedPanels";

/** What goes beside the conversation. It's never empty, so the page keeps its shape. */
export function Beside({ view }: Readonly<{ view?: CallView }>) {
  const nothing =
    !view ||
    [view.card, view.details, view.application, view.callback].every(
      (item) => item === null,
    );
  if (nothing)
    return (
      <p className="panel beside empty">
        When Lakshmi recommends a card, you&rsquo;ll see its costs and rewards
        here.
      </p>
    );
  const { card, details, application, bank } = view;
  // The Key Fact Statement has all of this for the card that was applied for.
  const inStatement = card?.card_id === application?.card_id;
  return (
    <div className="beside">
      <SavedPanels view={view} />
      {details && !application && <DetailsPanel details={details} />}
      {card && !inStatement && <CardPanel card={card} bank={bank} />}
    </div>
  );
}
