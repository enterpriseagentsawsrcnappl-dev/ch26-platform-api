import { useMemo, useState } from 'react';
import { api, buildUrl, getToken } from '../api/client';
import type { OpenApiDocument } from '../api/types';
import { Card, EmptyState, ErrorBanner, PageHeader, Skeleton } from '../components/ui';
import { Icon } from '../components/icons';
import { useAsync } from '../hooks/useAsync';
import {
  filterOperations,
  flattenOperations,
  groupByTag,
  isSimpleGet,
  requestSchemaName,
  responseSchemaNames,
  type FlatOperation,
} from '../lib/openapi';

/** Loads /openapi.json (public) and renders every operation, grouped by tag. */
export function ApiReferencePage() {
  const doc = useAsync(() => api<OpenApiDocument>('/openapi.json', { auth: false }), []);
  const [query, setQuery] = useState('');

  const groups = useMemo(() => {
    if (!doc.data) return [];
    return groupByTag(filterOperations(flattenOperations(doc.data), query), (doc.data.tags ?? []).map((t) => t.name));
  }, [doc.data, query]);

  const total = doc.data ? flattenOperations(doc.data).length : 0;

  return (
    <>
      <PageHeader
        eyebrow="Developer"
        title="API reference"
        subtitle="Every operation from /openapi.json, grouped by tag, with its request and response model names. Swagger UI is the interactive version."
        actions={
          <>
            <a className="btn btn-primary" href="/docs" target="_blank" rel="noreferrer">
              <Icon name="external" size={16} /> Open Swagger UI
            </a>
            <a className="btn" href="/openapi.json" target="_blank" rel="noreferrer">
              <Icon name="api" size={16} /> Raw openapi.json
            </a>
          </>
        }
      />

      <Card delay={0}>
        {doc.loading && !doc.data ? (
          <Skeleton lines={3} />
        ) : doc.error !== null ? (
          <ErrorBanner error={doc.error} onRetry={doc.reload} />
        ) : doc.data ? (
          <div className="row spread">
            <div>
              <h2>{doc.data.info.title}</h2>
              <p className="small muted">
                version {doc.data.info.version} · OpenAPI {doc.data.openapi} · {total} operations
              </p>
            </div>
            <div className="search-box" style={{ minWidth: 260, flex: 1, maxWidth: 420 }}>
              <label htmlFor="api-search" className="sr-only">Filter operations</label>
              <input id="api-search" type="search" placeholder="Filter by path, method, summary or tag" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
          </div>
        ) : null}
      </Card>

      {doc.data && groups.length === 0 && <EmptyState title="No operations match" text="Clear the filter to see every route." icon="api" />}

      {groups.map(([tag, items]) => (
        <section key={tag} aria-label={`${tag} operations`} style={{ marginBottom: 8 }}>
          <h2 className="letter-head" style={{ position: 'static' }}>
            {tag} <span className="small muted">({items.length})</span>
          </h2>
          {items.map((item) => (
            <OperationCard key={`${item.method}-${item.path}`} item={item} />
          ))}
        </section>
      ))}
    </>
  );
}

export function OperationCard({ item }: { item: FlatOperation }) {
  const [open, setOpen] = useState(false);
  const [tryResult, setTryResult] = useState<string | null>(null);
  const [tryBusy, setTryBusy] = useState(false);
  const { op } = item;
  const body = requestSchemaName(op);
  const responses = responseSchemaNames(op);

  const tryIt = async () => {
    setTryBusy(true);
    try {
      const token = getToken();
      const res = await fetch(buildUrl(item.path), {
        headers: token ? { Authorization: `Bearer ${token}`, Accept: 'application/json' } : { Accept: 'application/json' },
      });
      const text = await res.text();
      setTryResult(`HTTP ${res.status} · trace ${res.headers.get('X-Trace-Id') ?? 'n/a'}\n${text.slice(0, 2000)}`);
    } catch (err) {
      setTryResult(err instanceof Error ? err.message : 'Request failed');
    } finally {
      setTryBusy(false);
    }
  };

  return (
    <article className="card" style={{ padding: 14 }}>
      <button
        type="button"
        className="row spread op-toggle"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span className="row">
          <span className={`method method-${item.method.toLowerCase()}`}>{item.method}</span>
          <code>{item.path}</code>
        </span>
        <span className="small muted">{op.summary ?? ''}</span>
      </button>
      {open && (
        <div className="stack" style={{ marginTop: 12 }}>
          {op.description && <p className="small">{op.description}</p>}
          <p className="small">
            Tags: {op.tags?.map((t) => <span key={t} className="pill pill-neutral" style={{ marginRight: 6 }}>{t}</span>)}
          </p>
          {op.parameters && op.parameters.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th scope="col">Parameter</th><th scope="col">In</th><th scope="col">Required</th><th scope="col">Description</th></tr>
                </thead>
                <tbody>
                  {op.parameters.map((p) => (
                    <tr key={`${p.in}-${p.name}`}>
                      <td><code>{p.name}</code></td>
                      <td>{p.in}</td>
                      <td>{p.required ? 'yes' : 'no'}</td>
                      <td className="small">{p.description ?? ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="small">Request model: {body ? <code>{body}</code> : <span className="muted">none</span>}</p>
          <p className="small">
            Responses:{' '}
            {Object.entries(responses).map(([code, model]) => (
              <span key={code} className="pill pill-neutral" style={{ marginRight: 6 }}>
                {code}{model ? ` ${model}` : ''}
              </span>
            ))}
          </p>
          {isSimpleGet(item) && (
            <div>
              <button type="button" className="btn btn-sm" onClick={tryIt} disabled={tryBusy}>
                {tryBusy ? 'Sending...' : 'Try it (GET with your token)'}
              </button>
              {tryResult && <pre className="code-block" style={{ marginTop: 8 }}>{tryResult}</pre>}
            </div>
          )}
        </div>
      )}
    </article>
  );
}
