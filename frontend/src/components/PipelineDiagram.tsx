export const PIPELINE_STAGES = [
  { label: 'Ingestion', sub: 'supplier notices' },
  { label: 'Graph', sub: 'Postgres adjacency' },
  { label: 'pgvector', sub: 'cosine search' },
  { label: 'Agents', sub: 'typed, evidenced outputs' },
  { label: 'LangGraph', sub: 'checkpointed nodes' },
  { label: 'Approval gate', sub: 'single-use token' },
  { label: 'ERP sandbox', sub: 'no real ERP', erp: true },
] as const;

const BOX_W = 128;
const BOX_H = 66;
const GAP = 26;
const TOP = 36;

/** Architecture infographic. Dashes flow along the connectors; reduced motion stops the animation via CSS. */
export function PipelineDiagram() {
  const width = PIPELINE_STAGES.length * BOX_W + (PIPELINE_STAGES.length - 1) * GAP + 20;
  return (
    <svg className="pipeline-svg" viewBox={`0 0 ${width} 150`} role="img" aria-labelledby="pipeline-title pipeline-desc">
      <title id="pipeline-title">Platform pipeline</title>
      <desc id="pipeline-desc">
        Ingestion feeds the graph in Postgres, which feeds pgvector, then the agents, then LangGraph, then the approval gate,
        and finally the ERP sandbox.
      </desc>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#3b5ea6" />
        </marker>
      </defs>
      {PIPELINE_STAGES.slice(0, -1).map((stage, i) => {
        const x1 = 10 + i * (BOX_W + GAP) + BOX_W;
        const x2 = x1 + GAP;
        const y = TOP + BOX_H / 2;
        return (
          <line
            key={`flow-${stage.label}`}
            className="flow-line"
            x1={x1}
            y1={y}
            x2={x2}
            y2={y}
            markerEnd="url(#arrow)"
            data-testid="flow-connector"
          />
        );
      })}
      {PIPELINE_STAGES.map((stage, i) => {
        const x = 10 + i * (BOX_W + GAP);
        return (
          <g key={stage.label} transform={`translate(${x}, ${TOP})`}>
            <rect className={`pipeline-box${'erp' in stage && stage.erp ? ' erp' : ''}`} width={BOX_W} height={BOX_H} rx={8} />
            <text className="pipeline-label" x={BOX_W / 2} y={28} textAnchor="middle">
              {stage.label}
            </text>
            <text className="pipeline-sub" x={BOX_W / 2} y={48} textAnchor="middle">
              {stage.sub}
            </text>
          </g>
        );
      })}
      <text className="pipeline-sub" x={10} y={142}>
        Every mutation passes the approval gate. LLM output never authorises an action.
      </text>
    </svg>
  );
}
