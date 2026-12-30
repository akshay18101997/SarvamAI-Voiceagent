import { useTranscriptions } from "@livekit/components-react";

/** What has been said so far. */
export function Lines({ lakshmi }: Readonly<{ lakshmi?: string }>) {
  const lines = useTranscriptions();
  return (
    <div className="lines" role="region" aria-label="Conversation" tabIndex={0}>
      <ol aria-label="What you've both said">
        {lines.map(({ text, streamInfo, participantInfo }) => {
          const hers = participantInfo.identity === lakshmi;
          return (
            <li key={streamInfo.id} className={hers ? "hers" : "yours"}>
              <b>{hers ? "Lakshmi" : "You"}</b> {text}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
