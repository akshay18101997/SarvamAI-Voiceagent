interface Props {
  ticked: boolean;
  onTick: (ticked: boolean) => void;
}

/** A visitor ticks this before the first call. */
export function DemoTick({ ticked, onTick }: Readonly<Props>) {
  return (
    <label className="tick">
      <input
        type="checkbox"
        checked={ticked}
        onChange={(event) => {
          onTick(event.target.checked);
        }}
      />
      I understand this is a demo and not a real bank
    </label>
  );
}
