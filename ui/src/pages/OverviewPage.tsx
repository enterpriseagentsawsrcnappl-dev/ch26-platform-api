import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { api, ApiError, formatApiError } from '../api/client';
import type { AgentOut, HealthOut, KnowledgeSourceOut, Page, ReadyOut, RunOut, ToolOut, UserOut } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { RequestFlow } from '../components/RequestFlow';
import { Icon, type IconName } from '../components/icons';
import { BarRow, Card, CountUp, EmptyState, PageHeader, Spinner, StatusPill } from '../components/ui';
import { useAsync } from '../hooks/useAsync';
import { countBy, hasPermission, percent } from '../lib/helpers';

export const DEMO_USERNAMES = ['alice', 'dev', 'sec', 'biz', 'sre'] as const;

export interface HealthState {
  live: string;
  ready: string;
  readyChecks: Record<string, string>;
}

/** Liveness and readiness need no token. Readiness answers 503 with a body when the store is down. */
export async function loadHealth(): Promise<HealthState> {
  const live = await api<HealthOut>('/health/live', { auth: false }).then((h) => h.status).catch(() => 'unavailable');
  const ready = await api<ReadyOut>('/health/ready', { auth: false })
    .then((r) => ({ status: r.status, checks: r.checks }))
    .catch((err: unknown) => {
      if (err instanceof ApiError) return { status: 'degraded', checks: {} as Record<string, string> };
      return { status: 'unavailable', checks: {} as Record<string, string> };
    });
  return { live, ready: ready.status, readyChecks: ready.checks };
}

export interface Counts {
  agents: AgentOut[];
  runs: RunOut[];
  tools: ToolOut[];
  sources: KnowledgeSourceOut[];
  users: UserOut[];
}

type Settled<T> = { ok: true; items: T[] } | { ok: false; error: unknown };

async function list<T>(path: string, permission: string, can: (p: string) => boolean): Promise<Settled<T>> {
  if (!can(permission)) return { ok: false, error: new ApiError(403, { code: 'FORBIDDEN', message: 'Not permitted' }) };
  try {
    const page = await api<Page<T>>(path, { query: { limit: 100 } });
    return { ok: true, items: page.items };
  } catch (error) {
    return { ok: false, error };
  }
}

/** Overview data for the signed-in principal. Each list is loaded on its own; a refused list stays a card message. */
export async function loadOverview(can: (p: string) => boolean) {
  const [agents, runs, tools, sources, users] = await Promise.all([
    list<AgentOut>('/v1/agents', 'agents:read', can),
    list<RunOut>('/v1/runs', 'runs:read', can),
    list<ToolOut>('/v1/tools', 'tools:read', can),
    list<KnowledgeSourceOut>('/v1/knowledge-sources', 'knowledge:read', can),
    list<UserOut>('/v1/users', 'users:read', can),
  ]);
  return { agents, runs, tools, sources, users };
}

const AGENT_STATES = ['active', 'draft', 'disabled'];
const RUN_STATES = ['queued', 'running', 'succeeded', 'failed', 'cancelled'];

export function OverviewPage() {
  const { user, login } = useAuth();
  const health = useAsync(loadHealth, []);
  const [data, setData] = useState<Awaited<ReturnType<typeof loadOverview>> | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!user) {
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    loadOverview((p) => hasPermission(user, p)).then((result) => {
      if (cancelled) return;
      setData(result);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [user]);

  return (
    <>
      <PageHeader
        eyebrow="Platform"
        title="Control-plane overview"
        subtitle="Agents, tools, knowledge sources, runs and users behind one authenticated API. Sign in to load live counts from /v1."
        actions={
          <a className="btn" href="/docs" target="_blank" rel="noreferrer">
            Open Swagger UI
          </a>
        }
      />

      <Card title="How a request moves through the control plane" delay={0}>
        <RequestFlow />
      </Card>

      <div className="status-grid">
        <StatusCard title="Liveness" icon="shield" delay={60}>
          {health.loading && !health.data ? <Spinner /> : <StatusPill status={health.data?.live === 'ok' ? 'ok' : 'error'} label={health.data?.live === 'ok' ? 'live' : 'not reachable'} />}
          <p className="small muted">GET /health/live, no token</p>
        </StatusCard>
        <StatusCard title="Readiness" icon="runs" delay={120}>
          {health.loading && !health.data ? (
            <Spinner />
          ) : (
            <StatusPill status={health.data?.ready === 'ok' ? 'ok' : 'error'} label={health.data?.ready ?? 'unknown'} />
          )}
          <p className="small muted">
            GET /health/ready, store: {health.data?.readyChecks.store ?? 'n/a'}
          </p>
        </StatusCard>
        <StatusCard title="Agents" icon="agents" delay={180}>
          <CountCell loaded={data?.agents} loading={loading} permission="agents:read" />
          {data?.agents.ok && <Breakdown items={data.agents.items.map((a) => a.status)} states={AGENT_STATES} />}
        </StatusCard>
        <StatusCard title="Runs" icon="playground" delay={240}>
          <CountCell loaded={data?.runs} loading={loading} permission="runs:read" />
          {data?.runs.ok && <Breakdown items={data.runs.items.map((r) => r.status)} states={RUN_STATES} />}
        </StatusCard>
        <StatusCard title="Tools" icon="tools" delay={300}>
          <CountCell loaded={data?.tools} loading={loading} permission="tools:read" />
          {data?.tools.ok && (
            <Breakdown items={data.tools.items.map((t) => (t.enabled ? 'enabled' : 'disabled'))} states={['enabled', 'disabled']} />
          )}
        </StatusCard>
        <StatusCard title="Knowledge sources" icon="knowledge" delay={360}>
          <CountCell loaded={data?.sources} loading={loading} permission="knowledge:read" />
          {data?.sources.ok && <Breakdown items={data.sources.items.map((s) => s.classification)} states={['public', 'internal', 'confidential', 'restricted']} />}
        </StatusCard>
        <StatusCard title="Users" icon="user" delay={420}>
          <CountCell loaded={data?.users} loading={loading} permission="users:read" />
        </StatusCard>
      </div>

      {!user && (
        <Card title="Sign in to load live counts" delay={480}>
          <SignInForm onSubmit={login} />
        </Card>
      )}

    </>
  );
}

function StatusCard({ title, icon, delay, children }: { title: string; icon: IconName; delay: number; children: ReactNode }) {
  return (
    <section className="status-card enter" style={{ animationDelay: `${delay}ms` }} aria-label={title}>
      <header className="status-head">
        <span className="status-icon" aria-hidden="true"><Icon name={icon} size={18} /></span>
        <h2>{title}</h2>
      </header>
      {children}
    </section>
  );
}

function CountCell({
  loaded,
  loading,
  permission,
}: {
  loaded: Settled<unknown> | undefined;
  loading: boolean;
  permission: string;
}) {
  if (!loaded) {
    return <p className="small muted">{loading ? 'Loading...' : `Sign in to see counts (needs ${permission}).`}</p>;
  }
  if (!loaded.ok) {
    return <p className="small muted">Not available for this role ({permission}).</p>;
  }
  return (
    <p className="status-number">
      <CountUp value={loaded.items.length} />
      <span className="small muted"> {loaded.items.length >= 100 ? 'first 100 shown' : 'in total'}</span>
    </p>
  );
}

function Breakdown({ items, states }: { items: string[]; states: string[] }) {
  if (items.length === 0) return <EmptyState title="Nothing yet" />;
  const counts = countBy(items, (s) => s);
  const max = Math.max(1, ...Object.values(counts));
  return (
    <div className="breakdown">
      {states.map((state) => (
        <BarRow
          key={state}
          label={state.replace(/_/g, ' ')}
          value={counts[state] ?? 0}
          max={max}
          display={`${counts[state] ?? 0} (${percent(counts[state] ?? 0, items.length)}%)`}
          tone={state === 'failed' || state === 'restricted' || state === 'disabled' ? 'bad' : state === 'succeeded' || state === 'active' || state === 'enabled' ? 'good' : 'accent'}
        />
      ))}
    </div>
  );
}

function SignInForm({ onSubmit }: { onSubmit: (username: string, password: string) => Promise<unknown> }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(username, password);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
      setPassword('');
    }
  };

  return (
    <form className="stack" onSubmit={submit} aria-label="Sign in">
      <p className="small muted">
        Demo accounts: {DEMO_USERNAMES.join(', ')}. The local demo password is in the project README. Tokens are kept in
        sessionStorage only.
      </p>
      <div className="form-grid">
        <div>
          <label htmlFor="login-user">Username</label>
          <input id="login-user" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </div>
        <div>
          <label htmlFor="login-pass">Password</label>
          <input id="login-pass" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
      </div>
      {error !== null && <div className="banner banner-bad" role="alert">{formatApiError(error)}</div>}
      <div>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Signing in...' : 'Sign in'}
        </button>
      </div>
    </form>
  );
}
