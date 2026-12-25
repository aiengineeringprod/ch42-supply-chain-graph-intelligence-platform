import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiGet } from '../api/client';
import { useSession } from '../api/session';
import type { DashboardSummary } from '../api/types';
import { AnimatedCounter } from '../components/AnimatedCounter';
import { ErrorBanner } from '../components/ErrorBanner';
import { PipelineDiagram } from '../components/PipelineDiagram';
import { useAsync } from '../api/useAsync';

const TILES: { key: keyof DashboardSummary; label: string }[] = [
  { key: 'nodes', label: 'Graph nodes' },
  { key: 'edges_latest_snapshot', label: 'Edges (latest snapshot)' },
  { key: 'risk_events', label: 'Risk events' },
  { key: 'impact_assessments', label: 'Impact assessments' },
  { key: 'scenarios', label: 'Scenarios' },
  { key: 'documents_chunks', label: 'Document chunks' },
  { key: 'workflow_runs', label: 'Workflow runs' },
  { key: 'audit_events', label: 'Audit events' },
];

function toBars(record: Record<string, number>): { name: string; count: number }[] {
  return Object.entries(record)
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function DashboardPage() {
  const { token } = useSession();
  const summary = useAsync(token ? () => apiGet<DashboardSummary>('/v1/dashboard/summary', token) : null, [token]);

  return (
    <section aria-labelledby="dash-title">
      <h1 id="dash-title">Dashboard</h1>
      <p className="muted">Counts for the current tenant. Values are read from the API on each load.</p>
      {summary.error ? <ErrorBanner message={summary.error} /> : null}
      <div className="grid-tiles">
        {TILES.map((t) => (
          <div className="tile" key={t.key}>
            <div className="small muted">{t.label}</div>
            <AnimatedCounter value={summary.data ? Number(summary.data[t.key]) || 0 : 0} />
          </div>
        ))}
      </div>
      <div className="card">
        <h2>Architecture</h2>
        <PipelineDiagram />
      </div>
      <div className="two-col">
        <div className="card">
          <h2>Mitigations by status</h2>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={toBars(summary.data?.mitigations_by_status ?? {})}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#1f5fbf" name="Proposals" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <h2>Risk events by severity</h2>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={toBars(summary.data?.risk_by_severity ?? {})}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#9a5b00" name="Events" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </section>
  );
}
