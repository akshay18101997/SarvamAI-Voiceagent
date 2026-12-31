/** What Lakshmi said with a figure that nothing on the call explains. */
export function FiguresSection({
  sentences,
}: Readonly<{ sentences: string[] }>) {
  return (
    <section className="panel" aria-labelledby="figures-title">
      <h2 id="figures-title">Figures to check</h2>
      <p>
        Lakshmi gave a figure here that isn&rsquo;t in the bank&rsquo;s records,
        and that we couldn&rsquo;t work out from them or from what the customer
        said. It may still be right.
      </p>
      <ul>
        {sentences.map((sentence) => (
          <li key={sentence}>{sentence}</li>
        ))}
      </ul>
    </section>
  );
}
