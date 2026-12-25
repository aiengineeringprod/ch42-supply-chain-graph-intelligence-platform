import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { apiPost, apiRequest } from '../api/client';
import { useSession } from '../api/session';
import type { Page, RiskEvent, RiskEventInput, WorkflowRun } from '../api/types';
import { useAsync, errorMessage } from '../api/useAsync';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { StepProgress } from '../components/StepProgress';

const ACTIVE = new Set(['queued', 'running']);
const CANCELLABLE = new Set(['queued', 'running', 'awaiting_review']);
const RISK_KINDS: RiskEventInput['kind'][] = ['weather', 'geopolitical', 'supplier_alert', 'logistics', 'quality'];

function RiskEventForm({ token, onCreated }: { token: string; onCreated: () => void }) {
  const [title, setTitle] = useState('Port closure at Shanghai');
  const [kind, setKind] = useState<RiskEventInput['kind']>('logistics');
  const [severity, setSeverity] = useState(4);
  const [description, setDescription] = useState('Synthetic demo notice: port congestion delays shipments for two weeks.');
  const [eventTime, setEventTime] = useState(() => new Date().toISOString().slice(0, 16));
  const [sourceRef, setSourceRef] = useState('demo-notice-001');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const payload: RiskEventInput = {
        title,
        kind,
        severity,
        description,
        event_time: new Date(eventTime).toISOString(),
        source_kind: 'supplier_notice',
        source_ref: sourceRef,
      };
      await apiPost('/v1/risk-events', token, payload);
      setMessage('Risk event recorded. The model output for it is advisory until reviewed.');
      onCreated();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={submit} aria-labelledby="risk-form-title">
      <h2 id="risk-form-title">Record a risk event</h2>
      <p className="small muted">Risk text is untrusted content. It is stored and classified, never executed.</p>
      {error ? <ErrorBanner message={error} /> : null}
      {message ? <p className="banner banner-info" role="status">{message}</p> : null}
      <div className="form-row">
        <div className="field">
          <label htmlFor="risk-title">Title</label>
          <input id="risk-title" value={title} minLength={3} maxLength={200} onChange={(e) => setTitle(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="risk-kind">Kind</label>
          <select id="risk-kind" value={kind} onChange={(e) => setKind(e.target.value as RiskEventInput['kind'])}>
            {RISK_KINDS.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="risk-severity">Severity (1 to 5)</label>
          <input id="risk-severity" type="number" min={1} max={5} value={severity} onChange={(e) => setSeverity(Number(e.target.value))} />
        </div>
        <div className="field">
          <label htmlFor="risk-time">Event time</label>
          <input id="risk-time" type="datetime-local" value={eventTime} onChange={(e) => setEventTime(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="risk-source">Source reference</label>
          <input id="risk-source" value={sourceRef} onChange={(e) => setSourceRef(e.target.value)} required />
        </div>
      </div>
      <div className="field">
        <label htmlFor="risk-desc">Description</label>
        <textarea id="risk-desc" value={description} minLength={3} maxLength={4000} onChange={(e) => setDescription(e.target.value)} required />
      </div>
      <div className="form-row">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Recording' : 'Record risk event'}
        </button>
      </div>
    </form>
  );
}

export function RiskWorkflowPage() {
  const { token } = useSession();
  const [selectedRisk, setSelectedRisk] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  const riskList = useAsync<Page<RiskEvent>>(
    token ? () => apiRequest<Page<RiskEvent>>('/v1/risk-events?limit=20', { token }).then((r) => r.body) : null,
    [token, version],
  );
  const runList = useAsync<Page<WorkflowRun>>(
    token ? () => apiRequest<Page<WorkflowRun>>('/v1/workflows/runs?limit=20', { token }).then((r) => r.body) : null,
    [token, version],
  );

  const runDetail = useAsync<WorkflowRun>(
    token && selectedRun ? () => apiRequest<WorkflowRun>(`/v1/workflows/runs/${selectedRun}`, { token }).then((r) => r.body) : null,
    [token, selectedRun],
  );
  const run = runDetail.data;
  const active = run ? ACTIVE.has(run.status) : false;

  useEffect(() => {
    if (!active) return undefined;
    const timer = window.setInterval(() => runDetail.reload(), 1500);
    return () => window.clearInterval(timer);
    // runDetail.reload is stable; only the active flag and selection matter here.
  }, [active, selectedRun]);

  const visited = useMemo(() => new Set((run?.transitions ?? []).map((t) => t.node)), [run]);

  async function startRun() {
    if (!token || !selectedRisk) return;
    setStartError(null);
    try {
      const created = await apiPost<WorkflowRun>('/v1/workflows/runs', token, { risk_event_id: selectedRisk });
      setSelectedRun(created.id);
      setVersion((v) => v + 1);
    } catch (err) {
      setStartError(errorMessage(err));
    }
  }

  async function cancelRun() {
    if (!token || !selectedRun) return;
    setRunError(null);
    try {
      await apiPost(`/v1/workflows/runs/${selectedRun}/cancel`, token);
      runDetail.reload();
      setVersion((v) => v + 1);
    } catch (err) {
      setRunError(errorMessage(err));
    }
  }

  return (
    <section aria-labelledby="risk-title">
      <h1 id="risk-title">Risk Events and Workflow</h1>
      <p className="muted">Start the primary LangGraph workflow for a risk event and watch each node complete.</p>
      {token ? <RiskEventForm token={token} onCreated={() => setVersion((v) => v + 1)} /> : null}
      {riskList.error ? <ErrorBanner message={riskList.error} /> : null}
      {startError ? <ErrorBanner message={startError} /> : null}
      <div className="two-col">
        <div className="card">
          <h2>Risk events</h2>
          <div className="form-row">
            <button type="button" className="btn btn-primary" disabled={!selectedRisk || !token} onClick={() => void startRun()}>
              Start workflow run
            </button>
            <span className="small muted">{selectedRisk ? 'Risk event selected' : 'Select a risk event'}</span>
          </div>
          <div className="table-wrap">
            <table>
              <caption className="small muted">Select a risk event to start a run</caption>
              <thead>
                <tr>
                  <th scope="col">Select</th>
                  <th scope="col">Title</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Severity</th>
                  <th scope="col">Linked nodes</th>
                </tr>
              </thead>
              <tbody>
                {(riskList.data?.items ?? []).map((r) => (
                  <tr key={r.id}>
                    <td>
                      <input
                        type="radio"
                        name="risk-event"
                        aria-label={`Select risk event ${r.title}`}
                        checked={selectedRisk === r.id}
                        onChange={() => setSelectedRisk(r.id)}
                      />
                    </td>
                    <td>{r.title}</td>
                    <td>{r.kind}</td>
                    <td>{r.severity}</td>
                    <td>{r.linked_nodes.length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <div className="card">
          <h2>Workflow runs</h2>
          <div className="table-wrap">
            <table>
              <caption className="small muted">Select a run to see its status</caption>
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Status</th>
                  <th scope="col">Current node</th>
                </tr>
              </thead>
              <tbody>
                {(runList.data?.items ?? []).map((r) => (
                  <tr key={r.id} onClick={() => setSelectedRun(r.id)} className={r.id === selectedRun ? 'selected-row' : undefined}>
                    <td>
                      <button type="button" className="btn btn-secondary" onClick={() => setSelectedRun(r.id)} aria-label={`Open run ${r.id}`}>
                        {r.id.slice(0, 8)}
                      </button>
                    </td>
                    <td>
                      <StateBadge status={r.status} />
                    </td>
                    <td>{r.current_node ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      {run ? (
        <div className="card rise" aria-live="polite">
          <h2>
            Run {run.id.slice(0, 8)} <StateBadge status={run.status} />
          </h2>
          {active ? <p className="small muted">Refreshing every 1.5 seconds until the run reaches a terminal or review state.</p> : null}
          <StepProgress visited={visited} current={run.current_node} />
          {run.error ? <div className="banner banner-error">Run error: {run.error}</div> : null}
          {runError ? <ErrorBanner message={runError} /> : null}
          <button type="button" className="btn btn-danger" disabled={!CANCELLABLE.has(run.status)} onClick={() => void cancelRun()}>
            Cancel run
          </button>
          <h3>Transitions</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Node</th>
                  <th scope="col">From</th>
                  <th scope="col">To</th>
                  <th scope="col">At</th>
                </tr>
              </thead>
              <tbody>
                {(run.transitions ?? []).map((t, i) => (
                  <tr key={`${t.at}-${i}`}>
                    <td>{t.node}</td>
                    <td>{t.from ?? '-'}</td>
                    <td>
                      <StateBadge status={t.to} />
                    </td>
                    <td className="small">{new Date(t.at).toLocaleTimeString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </section>
  );
}
