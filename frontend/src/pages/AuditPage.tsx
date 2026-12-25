import { useState } from 'react';
import { apiRequest } from '../api/client';
import { useSession } from '../api/session';
import type { AuditEvent, Page } from '../api/types';
import { useAsync } from '../api/useAsync';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';

export function AuditPage() {
  const { token } = useSession();
  const [resourceType, setResourceType] = useState('');
  const [applied, setApplied] = useState('');
  const audit = useAsync<Page<AuditEvent>>(
    token
      ? () => {
          const q = applied ? `&resource_type=${encodeURIComponent(applied)}` : '';
          return apiRequest<Page<AuditEvent>>(`/v1/audit-events?limit=50${q}`, { token }).then((r) => r.body);
        }
      : null,
    [token, applied],
  );

  return (
    <section aria-labelledby="audit-title">
      <h1 id="audit-title">Audit trail</h1>
      <p className="muted">Append-only, newest first. Every decision and outcome is recorded with its correlation id.</p>
      <form
        className="form-row"
        onSubmit={(e) => {
          e.preventDefault();
          setApplied(resourceType.trim());
        }}
      >
        <div className="field">
          <label htmlFor="audit-type">Resource type</label>
          <input id="audit-type" value={resourceType} onChange={(e) => setResourceType(e.target.value)} placeholder="for example mitigation" />
        </div>
        <button type="submit" className="btn btn-secondary">
          Filter
        </button>
      </form>
      {audit.error ? <ErrorBanner message={audit.error} /> : null}
      <div className="card">
        <div className="table-wrap">
          <table>
            <caption className="small muted">{audit.data ? `${audit.data.total} events in total` : 'Loading'}</caption>
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Actor</th>
                <th scope="col">Action</th>
                <th scope="col">Resource</th>
                <th scope="col">Decision</th>
                <th scope="col">Outcome</th>
                <th scope="col">Correlation id</th>
              </tr>
            </thead>
            <tbody>
              {(audit.data?.items ?? []).map((e) => (
                <tr key={e.id}>
                  <td className="small">{new Date(e.created_at).toLocaleString()}</td>
                  <td className="small">{e.actor}</td>
                  <td className="mono small">{e.action}</td>
                  <td className="small">
                    {e.resource_type} <span className="mono">{e.resource_id.slice(0, 8)}</span>
                  </td>
                  <td>
                    <span className="tag">{e.decision}</span>
                  </td>
                  <td>
                    <StateBadge status={e.outcome} />
                  </td>
                  <td className="mono small">{e.correlation_id || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
