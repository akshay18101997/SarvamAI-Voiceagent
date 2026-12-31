import type { CallRecord } from "../types";
import { ApplicationSection } from "./ApplicationSection";
import { CallbackSection } from "./CallbackSection";
import { ChecksSection } from "./ChecksSection";
import { ConversationSection } from "./ConversationSection";
import { FiguresSection } from "./FiguresSection";
import { SummarySection } from "./SummarySection";
import { useDesk } from "./useDesk";

interface Props {
  callId: string;
  passcode: string;
}

/** One call in full. */
export function CallRecordPage({ callId, passcode }: Readonly<Props>) {
  const { data: call, problem } = useDesk<CallRecord>(
    `calls/${callId}`,
    passcode,
  );
  if (problem) return <p role="alert">{problem}</p>;
  if (!call) return <p>Opening the call</p>;
  return (
    <>
      <SummarySection call={call} />
      {call.figures_to_check.length > 0 && (
        <FiguresSection sentences={call.figures_to_check} />
      )}
      {call.application && (
        <ApplicationSection
          application={call.application}
          names={call.card_names}
        />
      )}
      {call.callback && <CallbackSection callback={call.callback} />}
      <ChecksSection call={call} />
      <ConversationSection call={call} />
    </>
  );
}
