interface Props {
  name: string;
  label: string;
  type: string;
  value: string;
  problem?: string;
  onType: (value: string) => void;
}

/** One box to type in, with what's wrong right under it. */
export function DetailField(props: Readonly<Props>) {
  const { name, label, type, value, problem, onType } = props;
  const problemId = `${name}-problem`;
  return (
    <>
      <label htmlFor={name}>{label}</label>
      <input
        id={name}
        name={name}
        type={type}
        autoComplete="off"
        aria-invalid={Boolean(problem)}
        aria-describedby={problem && problemId}
        value={value}
        onChange={(event) => {
          onType(event.target.value);
        }}
      />
      {problem && (
        <p id={problemId} className="problem" role="alert">
          {problem}
        </p>
      )}
    </>
  );
}
