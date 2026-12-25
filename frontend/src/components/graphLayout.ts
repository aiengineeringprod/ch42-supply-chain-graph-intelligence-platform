/**
 * Deterministic layered layout (no graph library). Layer = longest path from any source, with a
 * hard iteration cap so cycles in imported data cannot loop forever. Within a layer, nodes are
 * ordered by key, so the same input always produces the same picture.
 */
export interface LayoutInputNode {
  id: string;
  key: string;
}

export interface LayoutInputEdge {
  source: string;
  target: string;
}

export interface Placed {
  id: string;
  x: number;
  y: number;
  layer: number;
}

export interface LayoutResult {
  positions: Map<string, Placed>;
  width: number;
  height: number;
}

export interface LayoutOptions {
  colGap?: number;
  rowGap?: number;
  pad?: number;
}

export function layoutLayers(
  nodes: readonly LayoutInputNode[],
  edges: readonly LayoutInputEdge[],
  options: LayoutOptions = {},
): LayoutResult {
  const colGap = options.colGap ?? 190;
  const rowGap = options.rowGap ?? 62;
  const pad = options.pad ?? 48;

  const sorted = [...nodes].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  const known = new Set(sorted.map((n) => n.id));
  const usable = edges.filter((e) => e.source !== e.target && known.has(e.source) && known.has(e.target));

  const layer = new Map<string, number>();
  for (const n of sorted) layer.set(n.id, 0);
  const cap = sorted.length;
  for (let pass = 0; pass < cap; pass++) {
    let changed = false;
    for (const e of usable) {
      const next = (layer.get(e.source) ?? 0) + 1;
      if (next <= cap && next > (layer.get(e.target) ?? 0)) {
        layer.set(e.target, next);
        changed = true;
      }
    }
    if (!changed) break;
  }

  const columns = new Map<number, LayoutInputNode[]>();
  for (const n of sorted) {
    const l = layer.get(n.id) ?? 0;
    const col = columns.get(l) ?? [];
    col.push(n);
    columns.set(l, col);
  }

  const positions = new Map<string, Placed>();
  let maxRows = 1;
  for (const [l, col] of columns) {
    maxRows = Math.max(maxRows, col.length);
    col.forEach((n, idx) => {
      positions.set(n.id, { id: n.id, layer: l, x: pad + l * colGap, y: pad + idx * rowGap });
    });
  }
  const maxLayer = columns.size === 0 ? 0 : Math.max(...columns.keys());
  return {
    positions,
    width: pad * 2 + maxLayer * colGap + 120,
    height: pad * 2 + (maxRows - 1) * rowGap + 40,
  };
}
