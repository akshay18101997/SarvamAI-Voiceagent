import { useState } from "react";

/** Copies some text, and says whether that worked. */
export function CopyButton({
  text,
  children,
}: Readonly<{ text: string; children: string }>) {
  const [result, setResult] = useState("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setResult("Copied.");
    } catch {
      setResult("Your browser didn't allow that, so nothing was copied.");
    }
  }

  return (
    <p>
      <button type="button" className="quiet" onClick={() => void copy()}>
        {children}
      </button>{" "}
      <span role="status">{result}</span>
    </p>
  );
}
