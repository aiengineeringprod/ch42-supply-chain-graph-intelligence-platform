/** Response shapes, copied from backend/app/api/*.py and services/*.py. */

export interface Page<T> {
  items: T[];
  limit: number;
  offset: number;
  total: number;
}

export interface SnapshotSummary {
  id: string;
  version: number;
  source_name: string;
  status: string;
  node_count: number;
  edge_count: number;
  created_at: string;
}

export interface GraphNode {
  id: string;
  kind: string;
  key: string;
  name: string;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  status: 'confirmed' | 'inferred' | string;
  confidence: number;
  valid_from: string;
  valid_to: string | null;
}

export interface SnapshotDetail {
  snapshot: SnapshotSummary;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface DashboardSummary {
  nodes: number;
  edges_latest_snapshot: number;
  risk_events: number;
  impact_assessments: number;
  scenarios: number;
  documents_chunks: number;
  workflow_runs: number;
  audit_events: number;
  mitigations_by_status: Record<string, number>;
  risk_by_severity: Record<string, number>;
}

export interface EntityCandidate {
  node_id: string;
  key: string;
  kind: string;
  name: string;
  confidence: number;
  match_status: 'suggested' | 'confirmed';
  evidence_ref: string;
}

export interface RiskEvent {
  id: string;
  title: string;
  kind: string;
  severity: number;
  event_time: string;
  linked_nodes: EntityCandidate[];
  untrusted_content_note: string;
}

export interface RiskEventInput {
  title: string;
  kind: 'weather' | 'geopolitical' | 'supplier_alert' | 'logistics' | 'quality';
  severity: number;
  description: string;
  event_time: string;
  source_kind: 'supplier_notice' | 'weather_feed' | 'geo_feed' | 'logistics_feed';
  source_ref: string;
}

export interface WorkflowTransition {
  from: string | null;
  to: string;
  node: string;
  detail: unknown;
  at: string;
}

export interface WorkflowRun {
  id: string;
  risk_event_id: string;
  snapshot_id: string;
  status: string;
  current_node: string | null;
  error: string | null;
  state: Record<string, unknown>;
  version: number;
  created_by: string;
  created_at: string;
  updated_at: string;
  transitions?: WorkflowTransition[];
}

export interface PathStep {
  node_id: string;
  kind: string;
  key: string;
  name: string;
}

export interface ImpactPath {
  target_kind: string;
  target_key: string;
  depth: number;
  confidence: number;
  inferred: boolean;
  steps: PathStep[];
  edge_types: string[];
}

export interface ImpactResult {
  schema_version: string;
  agent_name: string;
  origin_key: string;
  confidence: number;
  evidence_refs: string[];
  inferred: boolean;
  notes: string[];
  affected_products: string[];
  affected_orders: string[];
  affected_shipments: string[];
  blast_radius: number;
  paths: ImpactPath[];
}

export interface ImpactAssessment {
  id: string;
  result: ImpactResult;
}

export interface CandidateCheck {
  supplier_key: string;
  supplier_name: string;
  feasible: boolean;
  failed_constraints: string[];
  unit_price_minor: number | null;
  currency: string | null;
  edge_confidence: number;
  inferred: boolean;
}

export interface ScenarioResult {
  component_key: string;
  disrupted_supplier_key: string;
  required_units: number;
  max_lead_time_days: number;
  checks: CandidateCheck[];
  recommended_supplier_key: string | null;
  feasible: boolean;
  confidence: number;
  notes: string[];
}

export interface ScenarioAssessment {
  id: string;
  feasible: boolean;
  result: ScenarioResult;
}

export interface Mitigation {
  id: string;
  action_type: string;
  target_node_id: string;
  params: Record<string, unknown>;
  status: string;
  external_ref: string | null;
  version: number;
  requested_by: string;
  created_at: string;
}

export interface Approval {
  id: string;
  proposal_id: string;
  status: string;
  requester: string;
  approver: string | null;
  expires_at: string;
  action_hash: string;
  approval_token?: string;
}

export interface SubmitResult {
  proposal_id: string;
  status: string;
  external_ref?: string | null;
  detail?: string;
}

export interface AuditEvent {
  id: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string;
  decision: string;
  outcome: string;
  approval_id: string | null;
  trace_id: string;
  correlation_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface IngestionRun {
  id: string;
  status: string;
  documents_loaded: number;
  chunks_written: number;
}

export interface DocumentHit {
  title: string;
  chunk_index: number;
  score: number;
  content: string;
}

export interface ToolSpec {
  name: string;
  description: string;
  policy_action: string;
  side_effect: string;
  requires_approval: boolean;
  idempotent: boolean;
  timeout_seconds: number;
}
