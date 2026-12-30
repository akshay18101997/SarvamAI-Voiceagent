import type { CallView } from "../types";
import { ApplicationPanel } from "./ApplicationPanel";
import { CallbackPanel } from "./CallbackPanel";

/** Whatever has been saved on a call. */
export function SavedPanels({ view }: Readonly<{ view: CallView }>) {
  const { application, application_card: card, callback, bank } = view;
  return (
    <>
      {application && card && (
        <ApplicationPanel application={application} card={card} bank={bank} />
      )}
      {callback && <CallbackPanel callback={callback} />}
    </>
  );
}
