import { useMemo } from 'react';
import type { GraphEdge, GraphNode } from '../api/types';
import { layoutLayers } from './graphLayout';

export const NODE_COLORS: Record<string, string> = {
  supplier: '#1f5fbf',
  component: '#1d7a46',
  facility: '#6b4fb0',
  route: '#0e7490',
  port: '#0f766e',
  product: '#c2410c',
  purchase_order: '#7c3aed',
  shipment: '#9a5b00',
};

export const EDGE_COLORS: Record<string, string> = {
  SUPPLIES: '#1f5fbf',
  ALTERNATIVE_SUPPLIER: '#7c3aed',
  USED_IN: '#1d7a46',
  ASSEMBLES: '#0e7490',
  FULFILLS: '#c2410c',
  SHIPPED_VIA: '#9a5b00',
  FEEDS: '#5b6676',
  DELIVERS_TO: '#b42318',
};

interface GraphViewProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function GraphView({ nodes, edges, selectedId, onSelect }: GraphViewProps) {
  const layout = useMemo(
    () =>
      layoutLayers(
        nodes.map((n) => ({ id: n.id, key: n.key })),
        edges.map((e) => ({ source: e.source, target: e.target })),
      ),
    [nodes, edges],
  );
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);

  return (
    <div>
      <div className="legend" aria-label="Graph legend">
        {Object.entries(NODE_COLORS).map(([kind, color]) => (
          <span className="legend-item" key={kind}>
            <span className="swatch" style={{ background: color }} aria-hidden="true" />
            {kind}
          </span>
        ))}
      </div>
      <div className="legend" aria-label="Edge legend">
        <span className="legend-item">
          <span className="line-swatch" aria-hidden="true" /> confirmed
        </span>
        <span className="legend-item">
          <span className="line-swatch inferred" aria-hidden="true" /> inferred (dashed)
        </span>
      </div>
      <svg
        className="graph-svg"
        viewBox={`0 0 ${Math.max(layout.width, 320)} ${Math.max(layout.height, 200)}`}
        role="img"
        aria-label={`Supply graph with ${nodes.length} nodes and ${edges.length} edges`}
      >
        <g>
          {edges.map((e) => {
            const a = layout.positions.get(e.source);
            const b = layout.positions.get(e.target);
            if (!a || !b) return null;
            const x1 = a.x + 14;
            const y1 = a.y;
            const x2 = b.x - 14;
            const y2 = b.y;
            const mid = (x1 + x2) / 2;
            const color = EDGE_COLORS[e.type] ?? '#5b6676';
            return (
              <path
                key={e.id}
                className={`graph-edge ${e.status === 'inferred' ? 'inferred' : 'confirmed'}`}
                d={`M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`}
                stroke={color}
                opacity={e.status === 'inferred' ? 0.7 : 1}
                data-edge-type={e.type}
                data-edge-status={e.status}
              >
                <title>{`${e.type} (${e.status}, confidence ${e.confidence})`}</title>
              </path>
            );
          })}
        </g>
        <g>
          {nodes.map((n) => {
            const p = layout.positions.get(n.id);
            if (!p) return null;
            const selected = n.id === selectedId;
            return (
              <g
                key={n.id}
                className={`graph-node${selected ? ' selected' : ''}`}
                role="button"
                tabIndex={0}
                aria-label={`${n.kind} ${n.key}, ${n.name}`}
                aria-pressed={selected}
                onClick={() => onSelect(n.id)}
                onKeyDown={(ev) => {
                  if (ev.key === 'Enter' || ev.key === ' ') {
                    ev.preventDefault();
                    onSelect(n.id);
                  }
                }}
              >
                <circle cx={p.x} cy={p.y} r={14} fill={NODE_COLORS[n.kind] ?? '#5b6676'} stroke="#ffffff" strokeWidth={1.5} />
                <text x={p.x + 18} y={p.y + 4}>
                  {n.key}
                </text>
              </g>
            );
          })}
        </g>
      </svg>
      <p className="muted small">
        {byId.size} nodes shown. Layers run left to right by longest path from a source. Click or press Enter on a node for details.
      </p>
    </div>
  );
}
