import { Card, StatusPill } from '../../components/ui';
import { ACCEPTANCE, IMPLEMENTED, NOT_EXERCISED, PRD_PATH, PURPOSE, SCOPE_NOTE } from '../../content/about';

/** Maps each acceptance status to a pill tone that exists in the shared stylesheet. */
const TONE: Record<string, string> = { met: 'PASS', 'met-local': 'available', partly: 'pending' };

export function AboutPage() {
  const implementedCount = IMPLEMENTED.length;
  return (
    <>
      <div className="grid grid-3">
        <Card delay={0} title="Purpose">
          <p>{PURPOSE}</p>
          <p className="small muted">PRD: <code className="wrap-text">{PRD_PATH}</code></p>
        </Card>
        <Card delay={60} title="Implemented">
          <p className="about-count"><span className="status-number">{implementedCount}</span></p>
          <p className="small muted">capabilities listed below, each covered by code or tests.</p>
        </Card>
        <Card delay={120} title="Not exercised">
          <p className="about-count"><span className="status-number">{NOT_EXERCISED.length}</span></p>
          <p className="small muted">limits the README records, quoted below.</p>
        </Card>
      </div>

      <Card title="What is implemented" delay={160}>
        <ul className="list-check">
          {IMPLEMENTED.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </Card>

      <Card title="What is not exercised (README)" delay={200}>
        <ul className="list-check list-warn">
          {NOT_EXERCISED.map((n) => (
            <li key={n.label}>
              <strong>{n.label}</strong> {n.text}
            </li>
          ))}
        </ul>
      </Card>

      <Card title="PRD acceptance criteria (section 8)" delay={240}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Criterion</th>
                <th scope="col">Status</th>
                <th scope="col">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {ACCEPTANCE.map((row) => (
                <tr key={row.criterion}>
                  <td>{row.criterion}</td>
                  <td>
                    <StatusPill status={TONE[row.status] ?? 'neutral'} label={row.statusText} />
                  </td>
                  <td className="small">{row.evidence}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">{SCOPE_NOTE}</p>
      </Card>
    </>
  );
}
