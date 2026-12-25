export interface GlossaryTerm {
  term: string;
  category: 'domain' | 'graph' | 'security' | 'agents' | 'data' | 'api';
  definition: string;
}

export const GLOSSARY: readonly GlossaryTerm[] = [
  { term: 'Supplier', category: 'domain', definition: 'An organisation that provides components or finished goods. Appears as a supplier node in the graph.' },
  { term: 'Component', category: 'domain', definition: 'A part that is used to build a product. Appears as a component node and is linked to suppliers.' },
  { term: 'Product', category: 'domain', definition: 'A finished item that is sold or built. Downstream of components in the dependency paths.' },
  { term: 'Purchase order', category: 'domain', definition: 'An order that commits supply for a product or component. Affected by a disruption when a path reaches it.' },
  { term: 'Shipment', category: 'domain', definition: 'A movement of goods along a route. Can be expedited as a mitigation.' },
  { term: 'Blast radius', category: 'domain', definition: 'The number of downstream entities, such as products, orders and shipments, reached by a disruption.' },
  { term: 'DependencyEdge', category: 'graph', definition: 'A typed, directed relationship between two graph nodes, such as SUPPLIES or USED_IN, with a status and a confidence.' },
  { term: 'Adjacency table', category: 'graph', definition: 'A table of source and target id pairs. It stores the graph in ordinary PostgreSQL tables with no separate graph database.' },
  { term: 'Recursive CTE', category: 'graph', definition: 'A WITH RECURSIVE SQL query that walks edges. In this project it is always capped by depth and row limits.' },
  { term: 'Bounded traversal', category: 'graph', definition: 'A graph walk limited to a maximum depth (1 to 6) and a row cap, so a large or cyclic graph cannot run away.' },
  { term: 'Snapshot', category: 'graph', definition: 'A versioned, immutable import of the graph. Analyses refer to a snapshot so results can be reproduced.' },
  { term: 'Confirmed edge', category: 'graph', definition: 'An edge that a trusted source or a human has verified. Drawn as a solid line.' },
  { term: 'Inferred edge', category: 'graph', definition: 'An edge the system derived. Drawn dashed and never presented as confirmed fact.' },
  { term: 'Provenance', category: 'data', definition: 'Where a fact came from: source kind, source reference, ingestion time and, when known, event time.' },
  { term: 'Confidence', category: 'data', definition: 'A score from 0 to 1 for a match or an edge. It is evidence for a human to weigh, not permission to act.' },
  { term: 'Entity resolution', category: 'data', definition: 'Mapping free text, such as a supplier name in a notice, to the closest graph node with a confidence and a confirmation step.' },
  { term: 'Tenant isolation', category: 'security', definition: 'Every query is scoped to the tenant in the verified token. One customer cannot read another customer data.' },
  { term: 'Policy', category: 'security', definition: 'The rule table that decides whether a role may perform an action such as impact.run or mitigation.create.' },
  { term: 'Approval', category: 'security', definition: 'A recorded human decision, approve or reject, on one specific proposal, with a reason and an expiry time.' },
  { term: 'Approval token', category: 'security', definition: 'A single-use secret issued once on approval and bound to the exact action hash. It is shown once and cannot be reused.' },
  { term: 'Idempotency key', category: 'api', definition: 'A client-chosen header of at least 8 characters. A repeated submit with the same key returns the stored outcome instead of acting again.' },
  { term: 'Unknown outcome', category: 'api', definition: 'The state when the system cannot confirm whether an ERP change happened, for example after a timeout. It must be reconciled, never retried blindly.' },
  { term: 'Reconciliation', category: 'api', definition: 'Checking the ERP record to resolve an unknown outcome to succeeded or failed.' },
  { term: 'RFC 9457 problem details', category: 'api', definition: 'The application/problem+json error format with title, detail, status and a correlation id.' },
  { term: 'Correlation id', category: 'api', definition: 'An id carried through requests, logs, audit rows and errors so one action can be traced end to end.' },
  { term: 'Append-only audit', category: 'security', definition: 'Audit rows can be inserted and read by the application role but not updated or deleted.' },
  { term: 'Untrusted content', category: 'security', definition: 'Text from outside the system, such as notices and feeds. It is stored and analysed but never treated as instructions.' },
  { term: 'Prompt injection', category: 'agents', definition: 'Instructions hidden in untrusted content that try to change an agent behaviour. Defended by treating content as data.' },
  { term: 'LangGraph node', category: 'agents', definition: 'One step in the workflow state machine, such as classify_risk. Each node has a timeout, a checkpoint and a transition record.' },
  { term: 'Allowlist', category: 'agents', definition: 'The fixed list of tools an agent may call. Anything not on the list is refused.' },
  { term: 'MCP tool', category: 'agents', definition: 'A tool exposed through the Model Context Protocol. It is subject to the same allowlist and policy checks as the API.' },
  { term: 'Mitigation proposal', category: 'agents', definition: 'A draft action, such as reroute_supply. It has no external effect until it is approved and submitted.' },
  { term: 'Embedding', category: 'data', definition: 'A vector of numbers that represents text for similarity search. The default hash embedder is deterministic but not semantic.' },
  { term: 'pgvector', category: 'data', definition: 'A PostgreSQL extension that stores embeddings and runs similarity search in the same database as the graph.' },
  { term: 'Cosine distance', category: 'data', definition: 'One minus the cosine similarity of two vectors. A smaller value means the texts are more similar.' },
  { term: 'Scenario', category: 'domain', definition: 'A what-if check of whether an alternate supplier can cover a component under capacity, lead time and inventory limits.' },
];
