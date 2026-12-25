import toolsData from '../../generated/tools.json';

export interface ToolEntry {
  id: string;
  name: string;
  group: string;
  version: string;
  versionSource: string;
  role: string;
  why: string;
}

export interface ToolsData {
  sources: { requirementsLock: string | null; pyproject: string; packageLock: string };
  tools: ToolEntry[];
}

const data = toolsData as ToolsData;

export function ToolsPage() {
  const usingRanges = data.sources.requirementsLock === null;
  return (
    <section aria-labelledby="tools-title">
      <h1 id="tools-title">Tools and Frameworks</h1>
      <p className="muted">
        Versions are read at build time from the lock files. Nothing here is typed by hand.
      </p>
      {usingRanges ? (
        <div className="banner banner-warn" role="note">
          backend/requirements.lock is not present yet. Python rows show the pinned ranges from backend/pyproject.toml and are marked
          "pinned range". npm rows come from frontend/package-lock.json.
        </div>
      ) : null}
      <div className="card table-wrap">
        <table>
          <caption className="small muted">{data.tools.length} tools, grouped by layer</caption>
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Layer</th>
              <th scope="col">Version</th>
              <th scope="col">Role</th>
              <th scope="col">Why it is here</th>
            </tr>
          </thead>
          <tbody>
            {data.tools.map((t) => (
              <tr key={t.id}>
                <td>
                  <strong>{t.name}</strong>
                </td>
                <td>
                  <span className="tag">{t.group}</span>
                </td>
                <td>
                  <span className="mono small">{t.version}</span>{' '}
                  {t.versionSource === 'pinned range' ? <span className="tag tag-pinned">pinned range</span> : null}
                  <div className="muted small">source: {t.versionSource}</div>
                </td>
                <td>{t.role}</td>
                <td>{t.why}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
