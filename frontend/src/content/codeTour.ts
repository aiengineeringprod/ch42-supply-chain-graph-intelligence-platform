/** Prose for the guided tour. Code itself is never typed here: it comes from src/generated/excerpts.json. */

export const FOLDER_MAP: readonly { path: string; purpose: string }[] = [
  { path: 'backend/app/main.py', purpose: 'Application factory, OpenAPI metadata, problem+json handlers and router wiring.' },
  { path: 'backend/app/api/', purpose: 'Thin HTTP routers, one per area (graph, risk, impact, scenarios, procurement, workflows, audit).' },
  { path: 'backend/app/core/', purpose: 'Configuration, dev and OIDC auth, policy, errors, correlation middleware and telemetry.' },
  { path: 'backend/app/services/', purpose: 'Use-case services that combine repositories, policy, audit and agents inside a transaction.' },
  { path: 'backend/app/agents/', purpose: 'Deterministic agent modules that return typed, evidenced, versioned outputs.' },
  { path: 'backend/app/tools/', purpose: 'The tool registry and allowlisted tool wrappers. Each tool declares its policy action and side effect.' },
  { path: 'backend/app/workflows/', purpose: 'The LangGraph primary workflow with timeouts, checkpoints and cancellation checks.' },
  { path: 'backend/app/domain/', purpose: 'Pydantic schemas and the explicit workflow and mitigation state machines.' },
  { path: 'db/init and backend/alembic', purpose: 'PostgreSQL extensions and versioned migrations.' },
  { path: 'frontend/', purpose: 'This console: React, Vite and TypeScript. It only talks to the API through /api.' },
];

export const REQUEST_FLOW: readonly string[] = [
  'The browser calls /api/... Nginx (or the Vite proxy) strips the /api prefix and forwards to the API with an X-Correlation-ID header.',
  'Correlation middleware keeps or creates a correlation id, and the rate limiter wraps every request.',
  'The bearer token is verified in the dependency layer, which yields a principal with a tenant id and roles.',
  'The route checks policy for the action (for example impact.run). A denied decision returns 403 as problem+json.',
  'The service runs inside one database transaction, scopes every query to the tenant, and writes an audit row.',
  'Agents run as pure functions over the data they were given. Their outputs carry schema_version, evidence and confidence.',
  'The response is returned. Errors use RFC 9457 problem details with a correlation_id, so the UI can show it.',
];

export const AGENT_NOTES: Record<string, string> = {
  'agent-base': 'Every agent output shares this contract: a schema version, an agent name, a confidence, evidence references and an inferred flag. extra="forbid" rejects unexpected fields.',
  'agent-entity': 'Ranks candidate graph nodes for free text and applies a threshold. Matches start as suggested and need a human confirmation before they count as confirmed.',
  'agent-graph': 'Checks edges against the node set before a snapshot is accepted. Invalid edges are reported, not silently dropped.',
  'agent-risk': 'Classifies a risk notice into a signal (kind, severity, timing). The notice is untrusted content, so its text is data and is never executed.',
  'agent-impact': 'Turns bounded traversal rows into affected products, orders and shipments, plus the explainable paths behind each result.',
  'agent-scenario': 'Applies deterministic checks (capacity, lead time, inventory buffer) to alternate suppliers. Prices are returned only for principals allowed to read them.',
  'agent-procurement': 'Drafts a reroute proposal. A draft has no external effect until a human approves it and the gate submits it.',
};

export const TOOL_NOTES: Record<string, string> = {
  'tool-registry': 'Only tools registered here can be called. Each entry declares its policy action, side effect, approval requirement and timeout.',
  'tool-graph': 'Graph and risk tools declare a read side effect and a policy action each. impact.assess is the exception: it is a local write that stores the assessment and needs impact.run.',
  'tool-procurement': 'mitigation.submit is the only external_mutation tool. It requires a single-use approval token, an Idempotency-Key and the procurement_manager role, so a tool call cannot bypass the gate.',
  'mcp-server': 'The MCP entry point would expose the allowlist to MCP hosts. In this checkout the directory exists but is empty, so the tour shows that status instead of inventing code.',
};
