import { Title } from "../shared/Title";
import { useDesk } from "./useDesk";

export function InstructionsPage({ passcode }: Readonly<{ passcode: string }>) {
  const { data, problem } = useDesk<{ instructions: string }>(
    "instructions",
    passcode,
  );
  return (
    <section className="panel">
      <Title>Lakshmi&rsquo;s instructions</Title>
      <p className="note">
        You can read these here, but not change them. She also gets the
        bank&rsquo;s cards, questions and answers, objections and scripts.
      </p>
      {problem && <p role="alert">{problem}</p>}
      {data && <div className="instructions">{data.instructions}</div>}
    </section>
  );
}
