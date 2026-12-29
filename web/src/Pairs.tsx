import type { ReactNode } from "react";

export type Pair = [name: string, value: ReactNode];

export function Mono({ text }: Readonly<{ text: string }>) {
  return <span className="mono">{text}</span>;
}

export function Pairs({ pairs }: Readonly<{ pairs: Pair[] }>) {
  return (
    <dl className="pairs">
      {pairs.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
