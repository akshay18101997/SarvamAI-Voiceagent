import { useEffect, useState } from "react";
import { ask } from "../api";
import type { CallView } from "../types";

const EVERY = 1000;

/** Ask the backend about a call once a second, until everything on it is saved. */
export function useCallView(callId: string, live: boolean) {
  const [view, setView] = useState<CallView>();
  const asking = live || view?.status === "in_progress";

  useEffect(() => {
    if (!asking) return;
    let current = true;
    let next: ReturnType<typeof setTimeout>;
    async function look() {
      try {
        const latest = await ask<CallView>(`/api/calls/${callId}`);
        if (current) setView(latest);
      } catch {
        // Keep showing what we have. The next look may get through.
      }
      if (current) next = setTimeout(() => void look(), EVERY);
    }
    void look();
    return () => {
      current = false;
      clearTimeout(next);
    };
  }, [callId, asking]);

  return view;
}
