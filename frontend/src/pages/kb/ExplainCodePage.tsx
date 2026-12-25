import excerptData from '../../generated/excerpts.json';
import { AGENT_NOTES, FOLDER_MAP, REQUEST_FLOW, TOOL_NOTES } from '../../content/codeTour';

export interface Excerpt {
  id: string;
  group: 'request-flow' | 'agent' | 'tool' | 'mcp';
  title: string;
  file: string;
  status: 'ok' | 'missing';
  startLine: number | null;
  endLine: number | null;
  text: string;
  note?: string;
}

const excerpts = (excerptData as { excerpts: Excerpt[] }).excerpts;

function ExcerptBlock({ excerpt, note }: { excerpt: Excerpt; note?: string }) {
  return (
    <div className="card" id={`excerpt-${excerpt.id}`}>
      <h3>{excerpt.title}</h3>
      <p className="small muted">
        {excerpt.file}
        {excerpt.startLine ? `, lines ${excerpt.startLine} to ${excerpt.endLine}` : ''}{' '}
        {excerpt.status === 'ok' ? <span className="tag tag-ok">excerpt from repo</span> : <span className="tag tag-missing">missing</span>}
      </p>
      {note ? <p>{note}</p> : null}
      {excerpt.status === 'ok' ? (
        <pre>
          <code>{excerpt.text}</code>
        </pre>
      ) : (
        <p className="banner banner-warn">{excerpt.note ?? 'Source not available in this checkout.'}</p>
      )}
    </div>
  );
}

function groupOf(group: Excerpt['group']): Excerpt[] {
  return excerpts.filter((e) => e.group === group);
}

export function ExplainCodePage() {
  const agentNote = (id: string) => AGENT_NOTES[id];
  const toolNote = (id: string) => TOOL_NOTES[id];
  return (
    <section className="kb-prose" aria-labelledby="code-title">
      <h1 id="code-title">Explain the Code</h1>
      <p>A guided tour. Every code excerpt below is read from the repository at build time by frontend/scripts/build-knowledge.mjs.</p>

      <h2>Folder map</h2>
      <ul>
        {FOLDER_MAP.map((f) => (
          <li key={f.path}>
            <span className="mono">{f.path}</span>: {f.purpose}
          </li>
        ))}
      </ul>

      <h2>Request flow</h2>
      <ol>
        {REQUEST_FLOW.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <div className="card">
        <h3>Where the request flow is implemented</h3>
        {groupOf('request-flow').map((e) => (
          <ExcerptBlock key={e.id} excerpt={e} />
        ))}
      </div>

      <h2>Agents</h2>
      <p>Each agent file is deterministic and returns a typed output. Agents never call the ERP.</p>
      {groupOf('agent').map((e) => (
        <ExcerptBlock key={e.id} excerpt={e} note={agentNote(e.id)} />
      ))}

      <h2>Tools</h2>
      <p>The tool registry is the allowlist. A tool that is not registered cannot be called.</p>
      {groupOf('tool').map((e) => (
        <ExcerptBlock key={e.id} excerpt={e} note={toolNote(e.id)} />
      ))}

      <h2>MCP server</h2>
      {groupOf('mcp').map((e) => (
        <ExcerptBlock key={e.id} excerpt={e} note={toolNote(e.id)} />
      ))}
    </section>
  );
}
