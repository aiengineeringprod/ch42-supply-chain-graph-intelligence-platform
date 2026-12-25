import { useMemo, useState } from 'react';
import { useSession } from '../api/session';
import { useSnapshotDetail, useSnapshotList } from '../api/useSnapshots';
import { ErrorBanner } from '../components/ErrorBanner';
import { GraphView } from '../components/GraphView';

export function GraphExplorerPage() {
  const { token } = useSession();
  const list = useSnapshotList(token);
  const [picked, setPicked] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const snapshotId = picked ?? list.data?.items[0]?.id ?? null;
  const detail = useSnapshotDetail(token, snapshotId);
  const nodes = useMemo(() => detail.data?.nodes ?? [], [detail.data]);
  const edges = useMemo(() => detail.data?.edges ?? [], [detail.data]);
  const node = nodes.find((n) => n.id === selectedNode) ?? null;
  const incident = node ? edges.filter((e) => e.source === node.id || e.target === node.id) : [];
  const nameOf = (id: string) => nodes.find((n) => n.id === id)?.key ?? id;

  return (
    <section aria-labelledby="graph-title">
      <h1 id="graph-title">Graph Explorer</h1>
      <p className="muted">
        Nodes are colored by kind. Confirmed edges are solid; inferred edges are dashed. Select a node to inspect it.
      </p>
      {list.error ? <ErrorBanner message={list.error} /> : null}
      {detail.error ? <ErrorBanner message={detail.error} /> : null}
      <div className="form-row">
        <div className="field">
          <label htmlFor="snapshot-select">Snapshot</label>
          <select
            id="snapshot-select"
            value={snapshotId ?? ''}
            onChange={(e) => {
              setPicked(e.target.value);
              setSelectedNode(null);
            }}
            disabled={!list.data || list.data.items.length === 0}
          >
            {(list.data?.items ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                v{s.version} {s.source_name} ({s.node_count} nodes, {s.edge_count} edges)
              </option>
            ))}
          </select>
        </div>
        {detail.loading ? <span className="muted small">Loading snapshot</span> : null}
      </div>
      <div className="graph-wrap">
        <div className="card">
          {nodes.length === 0 ? (
            <p className="muted">No nodes to show yet.</p>
          ) : (
            <GraphView nodes={nodes} edges={edges} selectedId={selectedNode} onSelect={setSelectedNode} />
          )}
        </div>
        <aside className="card" aria-labelledby="node-details-title">
          <h2 id="node-details-title">Node details</h2>
          {node ? (
            <div>
              <p>
                <strong>{node.key}</strong> <span className="muted">({node.kind})</span>
              </p>
              <p>{node.name}</p>
              <p className="mono small">id: {node.id}</p>
              <h3>Connected edges ({incident.length})</h3>
              <ul className="small">
                {incident.map((e) => (
                  <li key={e.id}>
                    {nameOf(e.source)} to {nameOf(e.target)} <span className="mono">{e.type}</span>{' '}
                    <span className={`tag ${e.status === 'inferred' ? 'tag-pinned' : 'tag-ok'}`}>{e.status}</span>{' '}
                    <span className="muted">confidence {e.confidence}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="muted">Select a node in the graph to see its details.</p>
          )}
        </aside>
      </div>
    </section>
  );
}
