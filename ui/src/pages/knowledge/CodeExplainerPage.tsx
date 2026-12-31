import { Card } from '../../components/ui';
import { EXCERPTS, LAYOUT, REQUEST_FLOW } from '../../content/codeExplainer';

export function CodeExplainerPage() {
  return (
    <>
      <Card delay={0} title="Code layout, file by file">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th scope="col">File</th><th scope="col">What it does</th></tr>
            </thead>
            <tbody>
              {LAYOUT.map((f) => (
                <tr key={f.file}>
                  <td><code>{f.file}</code></td>
                  <td className="small">{f.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card delay={80} title="One authenticated request, step by step">
        <ol className="timeline-steps">
          {REQUEST_FLOW.map((s, i) => (
            <li key={s.n} className="step-item" style={{ animationDelay: `${i * 80}ms` }}>
              <span className="step-num" aria-hidden="true">{s.n}</span>
              <div>
                <strong>{s.title}</strong>
                <p className="small">{s.detail}</p>
                <p className="small muted"><code>{s.where}</code></p>
              </div>
            </li>
          ))}
        </ol>
      </Card>

      <h2 className="letter-head" style={{ position: 'static' }}>Excerpts from the real files</h2>
      <div className="grid grid-2">
        {EXCERPTS.map((x, i) => (
          <Card key={x.id} delay={Math.min(i * 40, 400)} title={x.title}>
            <p className="small muted"><code>{x.file}</code></p>
            <pre className="code-block"><code>{x.code}</code></pre>
            <p className="small">{x.explanation}</p>
          </Card>
        ))}
      </div>
    </>
  );
}
