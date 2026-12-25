import { useState, type FormEvent } from 'react';
import { apiPost, apiRequest } from '../api/client';
import { useSession } from '../api/session';
import type { GraphNode, ImpactAssessment, Page, RiskEvent, ScenarioAssessment, CandidateCheck } from '../api/types';
import { errorMessage, useAsync } from '../api/useAsync';
import { useSnapshotDetail, useSnapshotList } from '../api/useSnapshots';
import { ErrorBanner } from '../components/ErrorBanner';

/** Price is shown only when the response includes it (policy: price.read). Otherwise it is restricted. */
export function priceLabel(check: Pick<CandidateCheck, 'unit_price_minor' | 'currency'>): string {
  if (check.unit_price_minor === null || check.unit_price_minor === undefined) return 'restricted';
  return `${check.unit_price_minor} ${check.currency ?? ''} (minor units)`.trim();
}

function ImpactSection({ token }: { token: string }) {
  const [riskId, setRiskId] = useState<string>('');
  const [result, setResult] = useState<ImpactAssessment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const risks = useAsync<Page<RiskEvent>>(() => apiRequest<Page<RiskEvent>>('/v1/risk-events?limit=20', { token }).then((r) => r.body), [token]);

  async function run(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await apiPost<ImpactAssessment>('/v1/impact-assessments', token, { risk_event_id: riskId, max_depth: 5 }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const impact = result?.result;
  return (
    <section className="card" aria-labelledby="impact-title">
      <h2 id="impact-title">Impact of a risk event</h2>
      <p className="small muted">Traversal is bounded to a maximum depth of 5 with row caps in the backend.</p>
      {error ? <ErrorBanner message={error} /> : null}
      {risks.error ? <ErrorBanner message={risks.error} /> : null}
      <form className="form-row" onSubmit={run}>
        <div className="field">
          <label htmlFor="impact-risk">Risk event</label>
          <select id="impact-risk" value={riskId} onChange={(e) => setRiskId(e.target.value)} required>
            <option value="">Choose a risk event</option>
            {(risks.data?.items ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.title}
              </option>
            ))}
          </select>
        </div>
        <button type="submit" className="btn btn-primary" disabled={!riskId || busy}>
          {busy ? 'Analyzing' : 'Run impact analysis'}
        </button>
      </form>
      {impact ? (
        <div className="rise">
          <p>
            Blast radius <strong>{impact.blast_radius}</strong>. Confidence {impact.confidence}.{' '}
            {impact.inferred ? <span className="tag tag-pinned">contains inferred edges</span> : <span className="tag tag-ok">confirmed edges only</span>}
          </p>
          <div className="two-col">
            <div>
              <h3>Affected products</h3>
              <p>{impact.affected_products.length ? impact.affected_products.join(', ') : 'None'}</p>
            </div>
            <div>
              <h3>Affected orders and shipments</h3>
              <p>Orders: {impact.affected_orders.length ? impact.affected_orders.join(', ') : 'none'}</p>
              <p>Shipments: {impact.affected_shipments.length ? impact.affected_shipments.join(', ') : 'none'}</p>
            </div>
          </div>
          <h3>Explainable paths</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Target</th>
                  <th scope="col">Depth</th>
                  <th scope="col">Confidence</th>
                  <th scope="col">Path</th>
                  <th scope="col">Edge types</th>
                </tr>
              </thead>
              <tbody>
                {impact.paths.map((p, i) => (
                  <tr key={`${p.target_key}-${i}`}>
                    <td>
                      {p.target_key} <span className="muted small">({p.target_kind})</span>
                    </td>
                    <td>{p.depth}</td>
                    <td>
                      {p.confidence} {p.inferred ? <span className="tag tag-pinned">inferred</span> : null}
                    </td>
                    <td className="mono small">{p.steps.map((s) => s.key).join(' to ')}</td>
                    <td className="small">{p.edge_types.join(', ')}</td>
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

function ScenarioSection({ token }: { token: string }) {
  const snaps = useSnapshotList(token);
  const snapshotId = snaps.data?.items[0]?.id ?? null;
  const detail = useSnapshotDetail(token, snapshotId);
  const nodes: GraphNode[] = detail.data?.nodes ?? [];
  const components = nodes.filter((n) => n.kind === 'component');
  const suppliers = nodes.filter((n) => n.kind === 'supplier');

  const [componentId, setComponentId] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [units, setUnits] = useState(500);
  const [leadTime, setLeadTime] = useState(30);
  const [result, setResult] = useState<ScenarioAssessment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(
        await apiPost<ScenarioAssessment>('/v1/scenarios', token, {
          component_node_id: componentId,
          disrupted_supplier_node_id: supplierId,
          required_units: units,
          max_lead_time_days: leadTime,
        }),
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const res = result?.result;
  return (
    <section className="card" aria-labelledby="scenario-title">
      <h2 id="scenario-title">What-if: replace a disrupted supplier</h2>
      <p className="small muted">Candidates are checked for capacity, lead time and inventory buffer. Results are deterministic, not LLM output.</p>
      {error ? <ErrorBanner message={error} /> : null}
      {snaps.error || detail.error ? <ErrorBanner message={snaps.error ?? detail.error ?? ''} /> : null}
      <form className="form-row" onSubmit={run}>
        <div className="field">
          <label htmlFor="scen-component">Component</label>
          <select id="scen-component" value={componentId} onChange={(e) => setComponentId(e.target.value)} required>
            <option value="">Choose</option>
            {components.map((n) => (
              <option key={n.id} value={n.id}>
                {n.key} {n.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="scen-supplier">Disrupted supplier</label>
          <select id="scen-supplier" value={supplierId} onChange={(e) => setSupplierId(e.target.value)} required>
            <option value="">Choose</option>
            {suppliers.map((n) => (
              <option key={n.id} value={n.id}>
                {n.key} {n.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="scen-units">Required units</label>
          <input id="scen-units" type="number" min={1} value={units} onChange={(e) => setUnits(Number(e.target.value))} />
        </div>
        <div className="field">
          <label htmlFor="scen-lead">Max lead time (days)</label>
          <input id="scen-lead" type="number" min={1} max={365} value={leadTime} onChange={(e) => setLeadTime(Number(e.target.value))} />
        </div>
        <button type="submit" className="btn btn-primary" disabled={!componentId || !supplierId || busy}>
          {busy ? 'Planning' : 'Run scenario'}
        </button>
      </form>
      {res ? (
        <div className="rise">
          <p>
            Result: <span className={`chip ${result?.feasible ? 'chip-pass' : 'chip-fail'}`}>{result?.feasible ? 'feasible' : 'not feasible'}</span>{' '}
            Recommended supplier: <strong>{res.recommended_supplier_key ?? 'none'}</strong>
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Candidate</th>
                  <th scope="col">Constraint check</th>
                  <th scope="col">Failed constraints</th>
                  <th scope="col">Unit price</th>
                </tr>
              </thead>
              <tbody>
                {res.checks.map((c) => (
                  <tr key={c.supplier_key}>
                    <td>
                      {c.supplier_key} {c.supplier_name}
                    </td>
                    <td>
                      <span className={`chip ${c.feasible ? 'chip-pass' : 'chip-fail'}`}>{c.feasible ? 'pass' : 'fail'}</span>
                    </td>
                    <td>{c.failed_constraints.length ? c.failed_constraints.map((f) => <span className="chip chip-fail" key={f}>{f}</span>) : <span className="muted">none</span>}</td>
                    <td>{priceLabel(c)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {res.notes.map((n) => (
            <p className="small muted" key={n}>
              {n}
            </p>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function DependencySection({ token }: { token: string }) {
  const [productKey, setProductKey] = useState('PRD-DRV');
  const [query, setQuery] = useState<string | null>('PRD-DRV');
  const paths = useAsync(
    query ? () => apiRequest<Record<string, unknown>>(`/v1/products/${encodeURIComponent(query)}/dependency-paths`, { token }).then((r) => r.body) : null,
    [query, token],
  );
  const items = Array.isArray(paths.data?.paths) ? (paths.data?.paths as { terminal: { key: string; kind: string }; depth: number; confidence: number; edge_types: string[]; steps: { key: string }[] }[]) : [];
  return (
    <section className="card" aria-labelledby="deps-title">
      <h2 id="deps-title">Upstream dependency paths for a product</h2>
      {paths.error ? <ErrorBanner message={paths.error} /> : null}
      <form
        className="form-row"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(productKey.trim());
        }}
      >
        <div className="field">
          <label htmlFor="dep-product">Product key</label>
          <input id="dep-product" value={productKey} onChange={(e) => setProductKey(e.target.value)} />
        </div>
        <button type="submit" className="btn btn-secondary">
          Show paths
        </button>
      </form>
      {items.length === 0 && !paths.loading ? <p className="muted small">No paths returned.</p> : null}
      <ul>
        {items.map((p, i) => (
          <li key={i} className="small">
            Depth {p.depth}, confidence {p.confidence}, terminal {p.terminal.key} ({p.terminal.kind}): <span className="mono">{p.steps.map((s) => s.key).join(' to ')}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ImpactScenariosPage() {
  const { token } = useSession();
  return (
    <section aria-labelledby="impact-page-title">
      <h1 id="impact-page-title">Impact and Scenarios</h1>
      <p className="muted">Every path shown is explainable: the steps and edge types are returned by the bounded traversal.</p>
      {token ? (
        <>
          <ImpactSection token={token} />
          <ScenarioSection token={token} />
          <DependencySection token={token} />
        </>
      ) : (
        <p role="status">Requesting a demo token.</p>
      )}
    </section>
  );
}
