import { useCallback, useEffect, useState } from "react";
import { ask, Refused } from "../api";

export const UNAVAILABLE =
  "We can't reach the bank's records right now. Wait a minute, then try again.";

/** Read something only the team can see. The passcode goes in a header and nowhere else. */
export function readDesk<T>(path: string, passcode: string) {
  return ask<T>(`/api/desk/${path}`, {
    headers: { "X-Desk-Passcode": passcode },
  });
}

export function useDesk<T>(path: string, passcode: string) {
  const [data, setData] = useState<T>();
  const [problem, setProblem] = useState("");

  const read = useCallback(async () => {
    try {
      setData(await readDesk<T>(path, passcode));
      setProblem("");
    } catch (error) {
      setProblem(
        error instanceof Refused && error.status === 404
          ? "There's no call here. Go back to the list and choose one."
          : UNAVAILABLE,
      );
    }
  }, [path, passcode]);

  useEffect(() => {
    void read();
  }, [read]);

  return { data, problem, read };
}
