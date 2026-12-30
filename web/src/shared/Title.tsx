import { type ReactNode, useEffect, useRef } from "react";

/** A page's heading. It takes the focus, so a screen reader says what's new. */
export function Title({ children }: Readonly<{ children: ReactNode }>) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  return (
    <h1 ref={heading} tabIndex={-1}>
      {children}
    </h1>
  );
}
