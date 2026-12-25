"""Initial schema: tenants, graph (adjacency), pgvector embeddings, risk, impact, procurement, audit.

Revision ID: 0001
Revises:
Create Date: 2026-12-25
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DDL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE tenants (
  id uuid PRIMARY KEY,
  slug varchar(64) UNIQUE NOT NULL,
  name varchar(255) NOT NULL,
  created_at timestamptz DEFAULT now()
);

CREATE TABLE evidence_sources (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  kind varchar(40) NOT NULL,
  ref varchar(255) NOT NULL,
  content_hash varchar(64) NOT NULL,
  event_time timestamptz,
  ingested_at timestamptz DEFAULT now(),
  retention_days integer NOT NULL DEFAULT 2555
);
CREATE INDEX ix_evidence_sources_tenant_id ON evidence_sources (tenant_id);

CREATE TABLE graph_snapshots (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  version integer NOT NULL,
  source_name varchar(255) NOT NULL,
  status varchar(20) NOT NULL DEFAULT 'active',
  node_count integer NOT NULL DEFAULT 0,
  edge_count integer NOT NULL DEFAULT 0,
  created_at timestamptz DEFAULT now(),
  CONSTRAINT uq_snapshot_version UNIQUE (tenant_id, version)
);
CREATE INDEX ix_graph_snapshots_tenant_id ON graph_snapshots (tenant_id);

CREATE TABLE graph_nodes (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  kind varchar(32) NOT NULL,
  external_key varchar(120) NOT NULL,
  name varchar(255) NOT NULL,
  attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
  embedding vector(64),
  created_at timestamptz DEFAULT now(),
  CONSTRAINT uq_node_key UNIQUE (tenant_id, kind, external_key)
);
CREATE INDEX ix_graph_nodes_tenant_id ON graph_nodes (tenant_id);
CREATE INDEX ix_graph_nodes_embedding ON graph_nodes USING hnsw (embedding vector_cosine_ops);

CREATE TABLE graph_edges (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  snapshot_id uuid NOT NULL REFERENCES graph_snapshots(id) ON DELETE CASCADE,
  src_id uuid NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
  dst_id uuid NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
  edge_type varchar(40) NOT NULL,
  status varchar(12) NOT NULL,
  confidence double precision NOT NULL,
  valid_from timestamptz NOT NULL,
  valid_to timestamptz,
  source_id uuid REFERENCES evidence_sources(id),
  created_at timestamptz DEFAULT now(),
  CONSTRAINT uq_edge_in_snapshot UNIQUE (snapshot_id, src_id, dst_id, edge_type),
  CONSTRAINT ck_edge_confidence CHECK (confidence >= 0 AND confidence <= 1),
  CONSTRAINT ck_edge_status CHECK (status IN ('confirmed','inferred'))
);
CREATE INDEX ix_graph_edges_tenant_id ON graph_edges (tenant_id);
CREATE INDEX ix_graph_edges_snapshot_id ON graph_edges (snapshot_id);
CREATE INDEX ix_edges_traverse ON graph_edges (snapshot_id, src_id);
CREATE INDEX ix_edges_reverse ON graph_edges (snapshot_id, dst_id);

CREATE TABLE graph_edge_revisions (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  edge_id uuid NOT NULL REFERENCES graph_edges(id) ON DELETE CASCADE,
  revision integer NOT NULL,
  changes jsonb NOT NULL,
  reason varchar(500) NOT NULL,
  actor varchar(255) NOT NULL,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_graph_edge_revisions_tenant_id ON graph_edge_revisions (tenant_id);
CREATE INDEX ix_graph_edge_revisions_edge_id ON graph_edge_revisions (edge_id);

CREATE TABLE entity_matches (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  query_text varchar(500) NOT NULL,
  candidate_node_id uuid NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
  confidence double precision NOT NULL,
  match_status varchar(12) NOT NULL DEFAULT 'suggested',
  actor varchar(255) NOT NULL,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_entity_matches_tenant_id ON entity_matches (tenant_id);

CREATE TABLE risk_events (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  title varchar(200) NOT NULL,
  kind varchar(32) NOT NULL,
  severity integer NOT NULL CHECK (severity BETWEEN 1 AND 5),
  description text NOT NULL,
  event_time timestamptz NOT NULL,
  ingested_at timestamptz DEFAULT now(),
  source_id uuid REFERENCES evidence_sources(id),
  embedding vector(64),
  created_by varchar(255) NOT NULL
);
CREATE INDEX ix_risk_events_tenant_id ON risk_events (tenant_id);

CREATE TABLE risk_event_links (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  risk_event_id uuid NOT NULL REFERENCES risk_events(id) ON DELETE CASCADE,
  node_id uuid NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
  confidence double precision NOT NULL,
  link_status varchar(12) NOT NULL DEFAULT 'inferred'
);
CREATE INDEX ix_risk_event_links_tenant_id ON risk_event_links (tenant_id);

CREATE TABLE documents (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  evidence_id uuid NOT NULL REFERENCES evidence_sources(id) ON DELETE CASCADE,
  title varchar(255) NOT NULL,
  chunk_index integer NOT NULL,
  content text NOT NULL,
  embedding vector(64),
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_documents_tenant_id ON documents (tenant_id);
CREATE INDEX ix_documents_embedding ON documents USING hnsw (embedding vector_cosine_ops);

CREATE TABLE ingestion_runs (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  source varchar(64) NOT NULL,
  status varchar(20) NOT NULL,
  documents_loaded integer NOT NULL DEFAULT 0,
  chunks_written integer NOT NULL DEFAULT 0,
  error text,
  started_at timestamptz DEFAULT now(),
  finished_at timestamptz
);
CREATE INDEX ix_ingestion_runs_tenant_id ON ingestion_runs (tenant_id);

CREATE TABLE impact_assessments (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  snapshot_id uuid NOT NULL REFERENCES graph_snapshots(id),
  origin_node_id uuid NOT NULL REFERENCES graph_nodes(id),
  risk_event_id uuid REFERENCES risk_events(id),
  result jsonb NOT NULL,
  confidence double precision NOT NULL,
  created_by varchar(255) NOT NULL,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_impact_assessments_tenant_id ON impact_assessments (tenant_id);

CREATE TABLE scenarios (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  snapshot_id uuid NOT NULL REFERENCES graph_snapshots(id),
  component_node_id uuid NOT NULL REFERENCES graph_nodes(id),
  constraints jsonb NOT NULL,
  result jsonb NOT NULL,
  feasible boolean NOT NULL,
  created_by varchar(255) NOT NULL,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_scenarios_tenant_id ON scenarios (tenant_id);

CREATE TABLE mitigation_proposals (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  action_type varchar(40) NOT NULL,
  target_node_id uuid NOT NULL REFERENCES graph_nodes(id),
  params jsonb NOT NULL,
  status varchar(20) NOT NULL,
  impact_assessment_id uuid REFERENCES impact_assessments(id),
  scenario_id uuid REFERENCES scenarios(id),
  workflow_run_id uuid,
  external_ref varchar(120),
  requested_by varchar(255) NOT NULL,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now()
);
CREATE INDEX ix_mitigation_proposals_tenant_id ON mitigation_proposals (tenant_id);

CREATE TABLE approvals (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  proposal_id uuid NOT NULL REFERENCES mitigation_proposals(id) ON DELETE CASCADE,
  action_hash varchar(64) NOT NULL,
  requester varchar(255) NOT NULL,
  approver varchar(255),
  status varchar(12) NOT NULL,
  token_hash varchar(64),
  reason varchar(500) NOT NULL,
  expires_at timestamptz NOT NULL,
  decided_at timestamptz,
  consumed_at timestamptz,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_approvals_tenant_id ON approvals (tenant_id);

CREATE TABLE idempotency_keys (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  scope varchar(80) NOT NULL,
  key varchar(128) NOT NULL,
  request_hash varchar(64) NOT NULL,
  status_code integer,
  response jsonb,
  created_at timestamptz DEFAULT now(),
  CONSTRAINT uq_idempotency UNIQUE (tenant_id, scope, key)
);

CREATE TABLE erp_sandbox_records (
  id uuid PRIMARY KEY,
  idempotency_key varchar(128) NOT NULL,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  payload jsonb NOT NULL,
  external_ref varchar(120) NOT NULL,
  created_at timestamptz DEFAULT now(),
  CONSTRAINT uq_erp_key_per_tenant UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE workflow_runs (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  risk_event_id uuid NOT NULL REFERENCES risk_events(id),
  snapshot_id uuid NOT NULL REFERENCES graph_snapshots(id),
  status varchar(20) NOT NULL,
  current_node varchar(40),
  state jsonb NOT NULL DEFAULT '{}'::jsonb,
  error text,
  created_by varchar(255) NOT NULL,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now()
);
CREATE INDEX ix_workflow_runs_tenant_id ON workflow_runs (tenant_id);

CREATE TABLE workflow_transitions (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  run_id uuid NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
  from_status varchar(20),
  to_status varchar(20) NOT NULL,
  node varchar(40),
  detail jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_workflow_transitions_tenant_id ON workflow_transitions (tenant_id);
CREATE INDEX ix_workflow_transitions_run_id ON workflow_transitions (run_id);

-- Append-only audit trail. The application role is granted INSERT/SELECT only in deploy/ (Bicep notes);
-- the trigger below blocks UPDATE/DELETE for every role in the local stack.
CREATE TABLE audit_events (
  id uuid PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  actor varchar(255) NOT NULL,
  action varchar(80) NOT NULL,
  resource_type varchar(40) NOT NULL,
  resource_id varchar(64) NOT NULL,
  decision varchar(12) NOT NULL,
  outcome varchar(32) NOT NULL,
  approval_id uuid,
  trace_id varchar(64) NOT NULL DEFAULT '',
  correlation_id varchar(128) NOT NULL DEFAULT '',
  details jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz DEFAULT now()
);
CREATE INDEX ix_audit_tenant_created ON audit_events (tenant_id, created_at);

CREATE OR REPLACE FUNCTION audit_events_append_only() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_events is append-only';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_audit_append_only BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION audit_events_append_only();
"""

DOWN = """
DROP TABLE IF EXISTS audit_events, workflow_transitions, workflow_runs, erp_sandbox_records,
  idempotency_keys, approvals, mitigation_proposals, scenarios, impact_assessments, ingestion_runs,
  documents, risk_event_links, risk_events, entity_matches, graph_edge_revisions, graph_edges,
  graph_nodes, graph_snapshots, evidence_sources, tenants CASCADE;
"""


def _statements(sql: str) -> list[str]:
    """asyncpg executes one statement at a time; split on ';' line ends, keeping $$ bodies whole."""
    out, buf = [], ""
    for part in sql.split(";\n"):
        buf += part + ";\n"
        if buf.count("$$") % 2 == 0:
            stmt = buf.strip().rstrip(";").strip()
            if stmt:
                out.append(stmt)
            buf = ""
    return out


def upgrade() -> None:
    for stmt in _statements(DDL):
        op.execute(stmt)


def downgrade() -> None:
    for stmt in _statements(DOWN):
        op.execute(stmt)
