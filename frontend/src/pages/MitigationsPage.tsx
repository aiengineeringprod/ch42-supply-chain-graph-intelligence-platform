import { useState, type FormEvent } from 'react';
import { apiPost, apiRequest } from '../api/client';
import { useSession } from '../api/session';
import type { Mitigation, Page, SubmitResult } from '../api/types';
import { errorMessage, useAsync } from '../api/useAsync';
import { useSnapshotDetail, useSnapshotList } from '../api/useSnapshots';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';

const ACTIONS = ['reroute_supply', 'expedite_shipment'] as const;

function CreateProposal({ token, onCreated }: { token: string; onCreated: () => void }) {
  const snaps = useSnapshotList(token);
  const detail = useSnapshotDetail(token, snaps.data?.items[0]?.id ?? null);
  const nodes = detail.data?.nodes ?? [];
  const [action, setAction] = useState<(typeof ACTIONS)[number]>('reroute_supply');
  const [target, setTarget] = useState('');
  const [error, setError] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiPost('/v1/mitigations', token, { action_type: action, target_node_id: target, params: {} });
      onCreated();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <form className="card" onSubmit={create} aria-labelledby="create-mit-title">
      <h2 id="create-mit-title">Draft a mitigation proposal</h2>
      <p className="small muted">Creating a proposal has no external effect. It starts in the proposed state.</p>
      {error ? <ErrorBanner message={error} /> : null}
      <div className="form-row">
        <div className="field">
          <label htmlFor="mit-action">Action</label>
          <select id="mit-action" value={action} onChange={(e) => setAction(e.target.value as (typeof ACTIONS)[number])}>
            {ACTIONS.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="mit-target">Target node</label>
          <select id="mit-target" value={target} onChange={(e) => setTarget(e.target.value)} required>
            <option value="">Choose</option>
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.key} {n.name} ({n.kind})
              </option>
            ))}
          </select>
        </div>
        <button type="submit" className="btn btn-primary" disabled={!target}>
          Create proposal
        </button>
      </div>
    </form>
  );
}

export function MitigationsPage() {
  const { token } = useSession();
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const list = useAsync<Page<Mitigation>>(
    token ? () => apiRequest<Page<Mitigation>>('/v1/mitigations?limit=50', { token }).then((r) => r.body) : null,
    [token, version],
  );

  async function reconcile(id: string) {
    if (!token) return;
    setError(null);
    setMessage(null);
    try {
      const out = await apiPost<SubmitResult>(`/v1/mitigations/${id}/reconcile`, token);
      setMessage(`Reconciled against the ERP record: ${out.status}${out.external_ref ? ` (ref ${out.external_ref})` : ''}.`);
      setVersion((v) => v + 1);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <section aria-labelledby="mit-title">
      <h1 id="mit-title">Mitigations</h1>
      <p className="muted">
        An unknown_outcome is resolved only by reconciliation against the ERP record. Blind retry is never offered.
      </p>
      {token ? <CreateProposal token={token} onCreated={() => setVersion((v) => v + 1)} /> : null}
      {error ? <ErrorBanner message={error} /> : null}
      {list.error ? <ErrorBanner message={list.error} /> : null}
      {message ? <p className="banner banner-info" role="status">{message}</p> : null}
      <div className="card">
        <h2>Proposals</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Proposal</th>
                <th scope="col">Action</th>
                <th scope="col">Status</th>
                <th scope="col">Version</th>
                <th scope="col">External ref</th>
                <th scope="col">Requested by</th>
                <th scope="col">Reconcile</th>
              </tr>
            </thead>
            <tbody>
              {(list.data?.items ?? []).map((m) => (
                <tr key={m.id}>
                  <td className="mono small">{m.id.slice(0, 8)}</td>
                  <td>{m.action_type}</td>
                  <td>
                    <StateBadge status={m.status} />
                  </td>
                  <td>{m.version}</td>
                  <td className="mono small">{m.external_ref ?? '-'}</td>
                  <td className="small">{m.requested_by}</td>
                  <td>
                    {m.status === 'unknown_outcome' ? (
                      <button type="button" className="btn btn-danger" onClick={() => void reconcile(m.id)} aria-label={`Reconcile proposal ${m.id.slice(0, 8)}`}>
                        Reconcile
                      </button>
                    ) : (
                      <span className="muted small">not needed</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
