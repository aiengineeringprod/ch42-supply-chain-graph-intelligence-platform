import { useMemo, useState } from 'react';
import { GLOSSARY, type GlossaryTerm } from '../../content/glossary';

/** Case-insensitive match on term, definition and category. An empty query returns everything. */
export function filterGlossary(terms: readonly GlossaryTerm[], query: string): GlossaryTerm[] {
  const q = query.trim().toLowerCase();
  if (!q) return [...terms];
  return terms.filter(
    (t) => t.term.toLowerCase().includes(q) || t.definition.toLowerCase().includes(q) || t.category.includes(q),
  );
}

export function GlossaryPage() {
  const [query, setQuery] = useState('');
  const results = useMemo(() => filterGlossary(GLOSSARY, query), [query]);
  return (
    <section aria-labelledby="glossary-title">
      <h1 id="glossary-title">Term glossary</h1>
      <p className="muted">Plain definitions for the domain and agentic terms used across the console and the backend.</p>
      <div className="form-row">
        <div className="field" style={{ minWidth: 320 }}>
          <label htmlFor="glossary-search">Search terms</label>
          <input id="glossary-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="for example idempotency" />
        </div>
        <span className="muted small" role="status">
          Showing {results.length} of {GLOSSARY.length} terms
        </span>
      </div>
      <dl className="card kb-prose">
        {results.map((t) => (
          <div key={t.term} style={{ marginBottom: '0.9rem' }}>
            <dt>
              <strong>{t.term}</strong> <span className="tag">{t.category}</span>
            </dt>
            <dd style={{ margin: '0.2rem 0 0 0' }}>{t.definition}</dd>
          </div>
        ))}
        {results.length === 0 ? <p className="muted">No term matches that search.</p> : null}
      </dl>
    </section>
  );
}
