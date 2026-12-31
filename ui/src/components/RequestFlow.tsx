import { Icon } from './icons';

/**
 * Animated SVG of one request through the control plane, and of a queued run.
 * The packets move with CSS keyframes; prefers-reduced-motion stops them (see index.css).
 * Every label is a real module or function name from app/.
 */
const READ_STEPS = [
  { x: 12, label: 'Client', sub: 'bearer token' },
  { x: 150, label: 'current_principal', sub: 'app/main.py' },
  { x: 288, label: 'rate_limited', sub: 'per tenant' },
  { x: 426, label: 'require(perm)', sub: 'app/main.py' },
  { x: 564, label: 'Route', sub: 'app/main.py' },
  { x: 702, label: 'tools.py', sub: 'domain functions' },
];

const RUN_STEPS = [
  { x: 150, label: 'create_run', sub: '202, Idempotency-Key' },
  { x: 380, label: 'execute_run', sub: 'background task' },
  { x: 610, label: 'OfflineModel', sub: 'no network call' },
];

export function RequestFlow() {
  return (
    <figure className="flow-figure" aria-labelledby="flow-title">
      <figcaption id="flow-title" className="sr-only">
        Request path through the control plane, with a queued run below it.
      </figcaption>
      <svg className="flow-svg" viewBox="0 0 860 250" role="img" aria-label="Request path: client, bearer check, rate limit, permission, route, domain functions, PostgreSQL. A queued run goes to a background executor and the offline model.">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill="var(--accent)" />
          </marker>
          <linearGradient id="node-grad" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--surface-3)" />
            <stop offset="100%" stopColor="var(--surface-2)" />
          </linearGradient>
        </defs>

        {READ_STEPS.slice(0, -1).map((s, i) => (
          <line key={`r-${i}`} x1={s.x + 110} y1={58} x2={READ_STEPS[i + 1].x} y2={58} className="flow-line" markerEnd="url(#arrow)" />
        ))}
        <path d="M 760 58 L 760 190 L 150 190" className="flow-line flow-line-run" markerEnd="url(#arrow)" />

        {READ_STEPS.map((s, i) => (
          <g key={s.label} className="flow-node" style={{ animationDelay: `${i * 120}ms` }}>
            <rect x={s.x} y={24} width={110} height={68} rx={12} fill="url(#node-grad)" stroke="var(--border)" />
            <text x={s.x + 55} y={52} textAnchor="middle" className="flow-label">{s.label}</text>
            <text x={s.x + 55} y={72} textAnchor="middle" className="flow-sub">{s.sub}</text>
          </g>
        ))}

        {RUN_STEPS.map((s, i) => (
          <g key={s.label} className="flow-node flow-node-run" style={{ animationDelay: `${600 + i * 120}ms` }}>
            <rect x={s.x} y={160} width={140} height={60} rx={12} fill="url(#node-grad)" stroke="var(--border)" />
            <text x={s.x + 70} y={184} textAnchor="middle" className="flow-label">{s.label}</text>
            <text x={s.x + 70} y={204} textAnchor="middle" className="flow-sub">{s.sub}</text>
          </g>
        ))}

        <circle r={6} className="flow-packet" cx={67} cy={58}>
          <title>request packet</title>
        </circle>
        <circle r={6} className="flow-packet flow-packet-run" cx={220} cy={190}>
          <title>run packet</title>
        </circle>
      </svg>
      <p className="small muted flow-legend">
        <Icon name="runs" size={14} /> A POST that queues a run returns 202 first; the executor then moves the run to succeeded or failed.
      </p>
    </figure>
  );
}
