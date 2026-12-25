import { useEffect, useMemo, useState } from 'react';
import { buildOperationRows, type OpenApiDoc, type OperationRow } from '../../content/openapi';
import { ErrorBanner } from '../../components/ErrorBanner';
import { errorMessage } from '../../api/useAsync';
import { API_BASE } from '../../api/client';

export function ApiReferencePage() {
  const [rows, setRows] = useState<OperationRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState('');

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/openapi.json`, { headers: { Accept: 'application/json' } })
      .then(async (res) => {
        if (!res.ok) throw new Error(`OpenAPI document returned HTTP ${res.status}`);
        return (await res.json()) as OpenApiDoc;
      })
      .then((doc) => {
        if (active) setRows(buildOperationRows(doc));
      })
      .catch((err: unknown) => {
        if (active) setError(errorMessage(err));
      });
    return () => {
      active = false;
    };
  }, []);

  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return rows ?? [];
    return (rows ?? []).filter((r) => `${r.method} ${r.path} ${r.summary} ${r.tags.join(' ')}`.toLowerCase().includes(q));
  }, [rows, filter]);

  return (
    <section aria-labelledby="api-title">
      <h1 id="api-title">API Reference</h1>
      <p className="muted">
        Loaded at runtime from <span className="mono">{API_BASE}/openapi.json</span>. Interactive docs:{' '}
        <a href={`${API_BASE}/docs`}>Swagger UI at {API_BASE}/docs</a>.
      </p>
      <p className="small muted">
        Curl examples use the web origin (port 3042) and an access token in $TOKEN. Get a token from POST /v1/auth/dev-token. Auth is derived from the
        route list: health, metrics and the dev token endpoint are public, and every other route needs Bearer.
      </p>
      {error ? <ErrorBanner message={error} /> : null}
      <div className="form-row">
        <div className="field" style={{ minWidth: 320 }}>
          <label htmlFor="api-filter">Filter operations</label>
          <input id="api-filter" type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="for example approvals" />
        </div>
        <span className="muted small" role="status">
          {rows ? `${visible.length} of ${rows.length} operations` : 'Loading operations'}
        </span>
      </div>
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Method</th>
              <th scope="col">Path</th>
              <th scope="col">Summary</th>
              <th scope="col">Tags</th>
              <th scope="col">Auth</th>
              <th scope="col">Request body</th>
              <th scope="col">Response codes</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => (
              <tr key={`${r.method} ${r.path}`}>
                <td>
                  <span className="tag">{r.method}</span>
                </td>
                <td className="mono small">{r.path}</td>
                <td>{r.summary}</td>
                <td className="small">{r.tags.join(', ')}</td>
                <td>{r.auth === 'Bearer' ? <span className="tag tag-pinned">Bearer</span> : <span className="tag">none</span>}</td>
                <td className="mono small">{r.requestBody || '-'}</td>
                <td className="small">{r.responses.join(', ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>Curl examples</h2>
      {visible.map((r) => (
        <details key={`curl-${r.method}-${r.path}`}>
          <summary>
            {r.method} {r.path}
          </summary>
          <pre>
            <code>{r.curl}</code>
          </pre>
        </details>
      ))}
    </section>
  );
}
