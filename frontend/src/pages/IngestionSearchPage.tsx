import { useState, type FormEvent } from 'react';
import { apiPost, apiRequest } from '../api/client';
import { useSession } from '../api/session';
import type { DocumentHit, IngestionRun } from '../api/types';
import { errorMessage, useAsync } from '../api/useAsync';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';

export function IngestionSearchPage() {
  const { token } = useSession();
  const [version, setVersion] = useState(0);
  const [runError, setRunError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [query, setQuery] = useState('port congestion');
  const [hits, setHits] = useState<DocumentHit[] | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const runs = useAsync<IngestionRun[]>(token ? () => apiRequest<IngestionRun[]>('/v1/ingestion/runs', { token }).then((r) => r.body) : null, [token, version]);

  async function runIngestion() {
    if (!token) return;
    setRunning(true);
    setRunError(null);
    try {
      await apiPost('/v1/ingestion/runs', token);
      setVersion((v) => v + 1);
    } catch (err) {
      setRunError(errorMessage(err));
    } finally {
      setRunning(false);
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setSearchError(null);
    try {
      const out = await apiRequest<{ query: string; hits: DocumentHit[] }>(`/v1/documents/search?q=${encodeURIComponent(query)}&limit=5`, { token });
      setHits(out.body.hits);
    } catch (err) {
      setSearchError(errorMessage(err));
    }
  }

  return (
    <section aria-labelledby="ingest-title">
      <h1 id="ingest-title">Ingestion and Search</h1>
      <p className="muted">Ingestion loads the synthetic supplier notices into pgvector. Search ranks chunks by cosine distance.</p>
      <div className="two-col">
        <div className="card">
          <h2>Ingestion runs</h2>
          {runError ? <ErrorBanner message={runError} /> : null}
          {runs.error ? <ErrorBanner message={runs.error} /> : null}
          <button type="button" className="btn btn-primary" onClick={() => void runIngestion()} disabled={running || !token}>
            {running ? 'Running ingestion' : 'Run ingestion'}
          </button>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Status</th>
                  <th scope="col">Documents</th>
                  <th scope="col">Chunks</th>
                </tr>
              </thead>
              <tbody>
                {(runs.data ?? []).map((r) => (
                  <tr key={r.id}>
                    <td className="mono small">{r.id.slice(0, 8)}</td>
                    <td>
                      <StateBadge status={r.status} />
                    </td>
                    <td>{r.documents_loaded}</td>
                    <td>{r.chunks_written}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <div className="card">
          <h2>Search documents</h2>
          {searchError ? <ErrorBanner message={searchError} /> : null}
          <form className="form-row" onSubmit={search}>
            <div className="field">
              <label htmlFor="doc-query">Query</label>
              <input id="doc-query" value={query} minLength={2} maxLength={300} onChange={(e) => setQuery(e.target.value)} required />
            </div>
            <button type="submit" className="btn btn-primary">
              Search
            </button>
          </form>
          {hits === null ? <p className="muted small">Run a search to see ranked chunks.</p> : null}
          {hits !== null && hits.length === 0 ? <p className="muted small">No documents matched. Run ingestion first.</p> : null}
          <ol>
            {(hits ?? []).map((h, i) => (
              <li key={`${h.title}-${h.chunk_index}-${i}`} className="small" style={{ marginBottom: '0.6rem' }}>
                <strong>{h.title}</strong> chunk {h.chunk_index}, score {h.score}
                <div className="muted">{h.content}</div>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
