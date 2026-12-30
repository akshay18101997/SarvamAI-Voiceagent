export interface Starting {
  starting: boolean;
  problem: string;
  onStart: () => void;
}

interface Props extends Pick<Starting, "starting" | "onStart"> {
  label: string;
  ready?: boolean;
}

/** It keeps the focus while a call starts, which a disabled button would lose. */
export function CallButton({
  label,
  ready = true,
  starting,
  onStart,
}: Readonly<Props>) {
  return (
    <button
      aria-disabled={starting || !ready}
      onClick={starting ? undefined : onStart}
    >
      {starting ? "Starting" : label}
    </button>
  );
}
