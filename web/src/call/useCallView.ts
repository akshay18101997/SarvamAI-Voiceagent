import { useEffect, useState } from "react";
import { ask } from "../api";
import type { CallView } from "../types";

const EVERY = 1000;

/**
 * Ask the backend about a call once a second, until everything on it is saved. A call
 * can end before the page has seen it start, so there's always a look after it stops.
 */
export function useCallView(callId: string, live: boolean) {
  const [view, setView] = useState<CallView>();

  useEffect(() => {
    let current = true;
    let asking = true;
    let next: ReturnType<typeof setTimeout>;
    async function look() {
      try {
        const latest = await ask<CallView>(`/api/calls/${callId}`);
        if (current) setView(latest);
        asking = live || latest.status === "in_progress";
      } catch {
        // Keep showing what we have. The next look may get through.
      }
      if (current && asking) next = setTimeout(() => void look(), EVERY);
    }
    void look();
    return () => {
      current = false;
      clearTimeout(next);
    };
  }, [callId, live]);

  return view;
}
