import { GLOSSARY, PageHeader } from "../ui";

export default function Help() {
  return (
    <>
      <PageHeader title="Help and glossary" sub="What the abbreviations and specialist words in the app mean, in plain language." />
      <section className="card">
        <h2>How an assessment works</h2>
        <ol>
          <li><strong>Gather.</strong> Create an engagement and invite the client's people to answer the questionnaire.</li>
          <li><strong>Assess.</strong> Score the indicators from their answers and the evidence you hold. Changes save by themselves.</li>
          <li><strong>Review.</strong> Clear the readiness checks, send it for review and approve it.</li>
          <li><strong>Report.</strong> Download the report. It is built automatically from the scores.</li>
        </ol>
      </section>
      <section className="card">
        <h2>Glossary</h2>
        <dl className="glossary">
          {Object.entries(GLOSSARY).map(([k, g]) => <div key={k}><dt>{g.name}{g.name !== k && /^[A-Z]+$/.test(k) ? ` (${k})` : ""}</dt><dd>{g.text}</dd></div>)}
        </dl>
      </section>
    </>
  );
}
