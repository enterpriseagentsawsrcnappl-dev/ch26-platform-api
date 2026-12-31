import { Card } from '../../components/ui';
import { TOOLS, type ToolEntry } from '../../content/tools';
import { countBy } from '../../lib/helpers';

export function ToolsFrameworksPage() {
  const kinds = countBy(TOOLS, (t) => t.kind);
  const kindEntries = Object.entries(kinds).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...Object.values(kinds));

  return (
    <>
      <Card delay={0} title="What the project is built from">
        <p className="small muted">
          {TOOLS.length} tools and frameworks, with the version pinned in pyproject.toml, ui/package.json or a Dockerfile.
          No cloud-provider SDK is listed: this project has no AWS adapter.
        </p>
        <div className="kind-bars">
          {kindEntries.map(([kind, n], i) => (
            <div key={kind} className="kind-row" style={{ animationDelay: `${i * 60}ms` }}>
              <span className="kind-name">{kind}</span>
              <span className="kind-track" aria-hidden="true">
                <span className="kind-fill" style={{ width: `${(n / max) * 100}%` }} />
              </span>
              <span className="small muted">{n}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid grid-2">
        {TOOLS.map((t, i) => (
          <ToolCard key={t.name} tool={t} delay={Math.min(i * 30, 600)} />
        ))}
      </div>
    </>
  );
}

function ToolCard({ tool, delay }: { tool: ToolEntry; delay: number }) {
  return (
    <article className="card enter tool-card" style={{ animationDelay: `${delay}ms` }}>
      <div className="row spread">
        <h3>{tool.name}</h3>
        <span className="pill pill-info">{tool.kind}</span>
      </div>
      <p className="small"><strong>Version:</strong> <code>{tool.version}</code></p>
      <p>{tool.role}</p>
      <p className="small muted"><strong>Where:</strong> <code className="wrap-text">{tool.where}</code></p>
    </article>
  );
}
