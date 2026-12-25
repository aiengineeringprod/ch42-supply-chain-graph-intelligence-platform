# Architecture

All diagrams are Mermaid source and render on GitHub. The system is a modular monolith (one API process, one MCP process, one PostgreSQL 16 + pgvector database, one nginx web container). There is no Kafka, Kubernetes or per-agent microservice.

## 1. Architecture (components)

```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>Vite + TypeScript]
  end
  subgraph Compose[docker compose]
    WEB[web: nginx<br/>port 3042]
    API[api: FastAPI + LangGraph<br/>port 8042]
    MCP[mcp: FastMCP<br/>port 9042]
    PG[(postgres 16<br/>pgvector<br/>port 5542)]
  end
  subgraph Agents[one module per agent]
    A1[entity_resolution_agent]
    A2[graph_construction_agent]
    A3[risk_signal_agent]
    A4[impact_analysis_agent]
    A5[scenario_planner_agent]
    A6[procurement_action_agent]
  end
  subgraph Tools[Allowlisted tool registry]
    REG[registry.py<br/>schema + policy + timeout + audit]
  end
  ERP[ERP sandbox adapter<br/>writes only to erp_sandbox_records]
  UI -->|/api proxy| WEB --> API
  MCP -->|same registry| REG
  API --> REG
  API --> Agents
  API --> PG
  MCP --> PG
  REG --> PG
  REG --> ERP
  ERP --> PG
```

## 2. Primary workflow sequence (LangGraph)

```mermaid
sequenceDiagram
  autonumber
  actor A as Analyst
  actor M as Procurement manager
  participant API as FastAPI
  participant WF as LangGraph orchestrator
  participant DB as PostgreSQL + pgvector
  participant ERP as ERP sandbox
  A->>API: POST /v1/risk-events (supplier notice)
  API->>DB: store evidence, risk event, embedding, links
  A->>API: POST /v1/workflows/runs
  API->>DB: create run (queued to running), checkpoint
  API->>WF: invoke graph
  WF->>DB: validate_request
  WF->>DB: resolve_entities (Entity Resolution Agent)
  WF->>DB: validate_graph (Graph Construction Agent)
  WF->>DB: classify_risk (Risk Signal Agent, untrusted text)
  WF->>DB: impact_analysis (bounded recursive CTE)
  WF->>DB: plan_scenario (Scenario Planner Agent)
  WF->>DB: draft_mitigation (proposal only, status proposed)
  WF->>DB: await_review (status awaiting_review)
  API-->>A: run with checkpointed state
  A->>API: POST /v1/approvals (request)
  M->>API: POST /v1/approvals/{id}/decision (not the requester)
  API-->>M: single-use approval_token (shown once)
  M->>API: POST /v1/mitigations/{id}/submit + Idempotency-Key + approval id + token
  API->>DB: consume approval atomically, status executing
  API->>ERP: submit (timeout bounded)
  alt confirmed
    ERP-->>API: external_ref
    API->>DB: succeeded
  else timeout after write
    API->>DB: unknown_outcome (202)
    M->>API: POST /v1/mitigations/{id}/reconcile
    API->>ERP: lookup by idempotency key (no blind retry)
  end
```

## 3. Data model

```mermaid
erDiagram
  TENANTS ||--o{ GRAPH_SNAPSHOTS : owns
  TENANTS ||--o{ GRAPH_NODES : owns
  GRAPH_SNAPSHOTS ||--o{ GRAPH_EDGES : contains
  GRAPH_NODES ||--o{ GRAPH_EDGES : "src / dst"
  GRAPH_EDGES ||--o{ GRAPH_EDGE_REVISIONS : "versioned history"
  EVIDENCE_SOURCES ||--o{ GRAPH_EDGES : "provenance"
  EVIDENCE_SOURCES ||--o{ DOCUMENTS : "chunks"
  RISK_EVENTS ||--o{ RISK_EVENT_LINKS : "linked entities"
  GRAPH_NODES ||--o{ RISK_EVENT_LINKS : ""
  GRAPH_SNAPSHOTS ||--o{ IMPACT_ASSESSMENTS : "analysed on"
  IMPACT_ASSESSMENTS ||--o{ MITIGATION_PROPOSALS : "motivates"
  SCENARIOS ||--o{ MITIGATION_PROPOSALS : "motivates"
  MITIGATION_PROPOSALS ||--o{ APPROVALS : "gated by"
  MITIGATION_PROPOSALS ||--o{ IDEMPOTENCY_KEYS : "submit scope"
  WORKFLOW_RUNS ||--o{ WORKFLOW_TRANSITIONS : "state history"
  TENANTS ||--o{ AUDIT_EVENTS : "append-only"
```

Design notes:

- Supply-chain entities (supplier, component, facility, port, route, product, purchase order, shipment) are rows in `graph_nodes` with a `kind`, so one adjacency model serves every traversal. Edges (`graph_edges`) carry type, `status` (confirmed or inferred), `confidence`, `valid_from`/`valid_to` and `source_id` (provenance).
- Graph snapshots are versions. An import copies the previous snapshot's edges and applies the new ones, so any two versions can be diffed.
- `graph_edge_revisions` gives analysts versioned corrections of edges.
- Money is integer minor units plus currency. Timestamps are UTC. Ids are UUIDs.

## 4. Traversal and similarity

- Impact and dependency paths use one bounded `WITH RECURSIVE` query over `graph_edges`. It has a depth cap (1 to 6), a row cap (`MAX_TRAVERSAL_ROWS`), a cycle check on the path array, a validity-interval filter (`as_of`), and it excludes inferred `ALTERNATIVE_SUPPLIER` edges from propagation.
- Entity resolution and document search use pgvector `cosine_distance` against HNSW indexes (`vector(64)`).
- Explicit name mentions score at least 0.92 so that a named supplier is never missed due to hashing noise.
