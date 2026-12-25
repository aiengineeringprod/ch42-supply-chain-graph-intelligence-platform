#!/usr/bin/env node
/*
 * Build-time knowledge generator for the in-app Knowledge Base.
 *
 * Reads REAL values from the repository and never invents them:
 *   - backend/requirements.lock ("name==version"). If it does not exist, the direct dependency
 *     specs in backend/pyproject.toml are used instead and marked "pinned range".
 *   - frontend/package-lock.json for npm package versions.
 *   - image references from docker-compose.yml and the Dockerfiles (FROM lines).
 *   - source excerpts from backend/** located by anchor text. A missing anchor fails the build,
 *     so a snippet can never silently drift or be typed by hand.
 *
 * Output: src/generated/tools.json and src/generated/excerpts.json
 */
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND = path.resolve(here, '..');
const REPO = path.resolve(FRONTEND, '..');
const OUT_DIR = path.join(FRONTEND, 'src', 'generated');

const read = (p) => readFileSync(p, 'utf8');
const repoPath = (...parts) => path.join(REPO, ...parts);

// Inside a Docker build context that contains only frontend/, ../backend does not exist. In that case the
// committed src/generated JSON is reused instead of regenerating it, so the build still succeeds.
if (!existsSync(path.join(REPO, 'backend')) && existsSync(path.join(OUT_DIR, 'tools.json')) && existsSync(path.join(OUT_DIR, 'excerpts.json'))) {
  console.log('[build-knowledge] ../backend not present (container context); using committed src/generated JSON');
  process.exit(0);
}

function fail(message) {
  console.error(`[build-knowledge] ${message}`);
  process.exit(1);
}

const normalize = (name) => name.toLowerCase().replace(/[_.]+/g, '-');

// ---------------------------------------------------------------- Python pins
function parseRequirementsLock(file) {
  const pins = new Map();
  for (const raw of read(file).split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const m = /^([A-Za-z0-9_.-]+)==([^\s;\\]+)/.exec(line);
    if (m) pins.set(normalize(m[1]), m[2]);
  }
  return pins;
}

const quoted = (s) => [...s.matchAll(/"([^"]+)"/g)].map((m) => m[1]);

function grabArray(text, key) {
  const multi = new RegExp(`^${key}\\s*=\\s*\\[\\s*$([\\s\\S]*?)^\\]\\s*$`, 'm').exec(text);
  if (multi) return quoted(multi[1]);
  const single = new RegExp(`^${key}\\s*=\\s*\\[(.*)\\]\\s*$`, 'm').exec(text);
  return single ? quoted(single[1]) : [];
}

function parsePyprojectSpecs(file) {
  const text = read(file);
  const specs = new Map();
  for (const spec of [...grabArray(text, 'dependencies'), ...grabArray(text, 'dev')]) {
    const m = /^([A-Za-z0-9_.-]+)(\[[^\]]*\])?\s*(.*)$/.exec(spec);
    if (m) specs.set(normalize(m[1]), m[3].trim() || 'unconstrained');
  }
  return specs;
}

const reqLockPath = repoPath('backend', 'requirements.lock');
const hasRequirementsLock = existsSync(reqLockPath);
const pyLock = hasRequirementsLock ? parseRequirementsLock(reqLockPath) : new Map();
const pySpecs = parsePyprojectSpecs(repoPath('backend', 'pyproject.toml'));

function pythonVersion(pkg) {
  const key = normalize(pkg);
  if (pyLock.has(key)) return { version: pyLock.get(key), versionSource: 'requirements.lock' };
  if (pySpecs.has(key)) return { version: pySpecs.get(key), versionSource: 'pinned range' };
  return { version: 'not pinned in repo', versionSource: 'not pinned' };
}

// ---------------------------------------------------------------- npm pins
const pkgLock = JSON.parse(read(path.join(FRONTEND, 'package-lock.json')));
function npmVersion(pkg) {
  const v = pkgLock.packages?.[`node_modules/${pkg}`]?.version;
  if (!v) fail(`npm package ${pkg} is not in frontend/package-lock.json`);
  return { version: v, versionSource: 'package-lock.json' };
}

// ---------------------------------------------------------------- image references
function fromLines(file) {
  if (!existsSync(file)) return [];
  return [...read(file).matchAll(/^FROM\s+(\S+)/gm)].map((m) => m[1]);
}
const composeImages = [...read(repoPath('docker-compose.yml')).matchAll(/^\s*image:\s*(\S+)/gm)].map((m) => m[1]);
const pythonImage = fromLines(repoPath('backend', 'Dockerfile'))[0] ?? 'not found';
const frontendFrom = fromLines(path.join(FRONTEND, 'Dockerfile'));
const nodeImage = frontendFrom.find((f) => f.startsWith('node:')) ?? 'not found';
const nginxImage = frontendFrom.find((f) => f.startsWith('nginx:')) ?? 'not found';
const postgresImage = composeImages.find((i) => i.includes('pgvector')) ?? 'not found';
const envExample = existsSync(repoPath('.env.example')) ? read(repoPath('.env.example')) : '';
const embeddingDeployment = /^AZURE_OPENAI_EMBEDDING_DEPLOYMENT=(.*)$/m.exec(envExample)?.[1]?.trim() ?? 'not set';

// ---------------------------------------------------------------- tools table
const py = (pkg) => () => pythonVersion(pkg);
const npm = (pkg) => () => npmVersion(pkg);
const fixed = (version, versionSource) => () => ({ version, versionSource });

const TOOL_DEFS = [
  { id: 'fastapi', name: 'FastAPI', group: 'backend', resolve: py('fastapi'),
    role: 'HTTP API framework and OpenAPI generator',
    why: 'Typed routes and dependency injection for auth and DB sessions; the OpenAPI document feeds the API reference page.' },
  { id: 'pydantic', name: 'Pydantic', group: 'backend', resolve: py('pydantic'),
    role: 'Request and response schemas',
    why: 'Models use extra="forbid", so unknown fields are rejected at the boundary.' },
  { id: 'sqlalchemy', name: 'SQLAlchemy (asyncio)', group: 'backend', resolve: py('sqlalchemy'),
    role: 'Async ORM and query layer',
    why: 'Queries are tenant-scoped; adjacency tables are traversed with bounded recursive CTEs.' },
  { id: 'asyncpg', name: 'asyncpg', group: 'backend', resolve: py('asyncpg'),
    role: 'PostgreSQL async driver under SQLAlchemy',
    why: 'Non-blocking database I/O for the API and workflow nodes.' },
  { id: 'alembic', name: 'Alembic', group: 'backend', resolve: py('alembic'),
    role: 'Schema migrations',
    why: 'Migrations run before uvicorn starts (see the api command in docker-compose.yml).' },
  { id: 'pgvector-py', name: 'pgvector (Python client)', group: 'backend', resolve: py('pgvector'),
    role: 'Vector column type and cosine distance for SQLAlchemy',
    why: 'Document and entity embeddings sit beside the graph in one PostgreSQL database.' },
  { id: 'langchain-core', name: 'LangChain core', group: 'backend', resolve: py('langchain-core'),
    role: 'Message, document and runnable abstractions',
    why: 'A common interface lets the embedder and LLM client be swapped without changing agents.' },
  { id: 'langchain-text-splitters', name: 'LangChain text splitters', group: 'backend', resolve: py('langchain-text-splitters'),
    role: 'Chunks supplier notices before embedding',
    why: 'Bounded chunk sizes keep embeddings and prompts predictable.' },
  { id: 'langgraph', name: 'LangGraph', group: 'backend', resolve: py('langgraph'),
    role: 'State machine for the primary workflow',
    why: 'Explicit nodes and edges from validate_request to await_review; the orchestrator checkpoints state and enforces timeouts.' },
  { id: 'mcp', name: 'MCP Python SDK', group: 'backend', resolve: py('mcp'),
    role: 'Model Context Protocol server and client',
    why: 'Exposes the tool allowlist to MCP hosts. The backend still enforces policy on every call.' },
  { id: 'pyjwt', name: 'PyJWT', group: 'backend', resolve: py('pyjwt'),
    role: 'Signs and verifies bearer tokens',
    why: 'Tokens carry tenant and role claims that every protected route checks.' },
  { id: 'otel-api', name: 'OpenTelemetry API', group: 'backend', resolve: py('opentelemetry-api'),
    role: 'Spans around workflow nodes',
    why: 'Traces connect the correlation id across API, workflow and ERP calls.' },
  { id: 'otel-sdk', name: 'OpenTelemetry SDK', group: 'backend', resolve: py('opentelemetry-sdk'),
    role: 'Tracer provider and exporter setup',
    why: 'Configured once at startup by the telemetry module.' },
  { id: 'prometheus-client', name: 'Prometheus client', group: 'backend', resolve: py('prometheus-client'),
    role: 'Counters and histograms exposed at /metrics',
    why: 'Workflow durations, agent transitions and tool failures can be scraped.' },
  { id: 'uvicorn', name: 'Uvicorn', group: 'backend', resolve: py('uvicorn'),
    role: 'ASGI server',
    why: 'Runs the FastAPI app inside the api container on port 8000.' },
  { id: 'httpx', name: 'HTTPX', group: 'backend', resolve: py('httpx'),
    role: 'HTTP client',
    why: 'Outbound calls are bounded by explicit timeouts.' },
  { id: 'pytest', name: 'pytest', group: 'backend-test', resolve: py('pytest'),
    role: 'Backend test runner',
    why: 'Unit, contract, security, failure and integration suites live under backend/tests.' },
  { id: 'pytest-asyncio', name: 'pytest-asyncio', group: 'backend-test', resolve: py('pytest-asyncio'),
    role: 'Async test support',
    why: 'asyncio_mode is set to auto in backend/pyproject.toml.' },
  { id: 'python-runtime', name: 'Python runtime', group: 'infrastructure', resolve: fixed(pythonImage, 'backend/Dockerfile FROM'),
    role: 'Backend base image', why: 'The API image is built from this slim Python base.' },
  { id: 'postgresql', name: 'PostgreSQL 16', group: 'infrastructure', resolve: fixed(postgresImage, 'docker-compose.yml image'),
    role: 'Graph, documents, workflow state and audit store',
    why: 'One engine holds adjacency tables, pgvector embeddings, workflow state and an append-only audit trail.' },
  { id: 'pgvector-ext', name: 'pgvector (extension)', group: 'infrastructure', resolve: fixed(postgresImage, 'docker-compose.yml image'),
    role: 'Cosine similarity for entities and documents',
    why: 'Bundled in the pgvector image, so no separate vector database is required.' },
  { id: 'compose', name: 'Docker Compose', group: 'infrastructure', resolve: fixed('Compose Specification (no version key)', 'docker-compose.yml'),
    role: 'Local stack orchestration', why: 'Starts postgres, api, mcp and web together with health checks.' },
  { id: 'nginx', name: 'Nginx', group: 'infrastructure', resolve: fixed(nginxImage, 'frontend/Dockerfile FROM'),
    role: 'Serves the SPA and proxies /api to the API',
    why: 'proxy_pass with a trailing slash strips the /api prefix; security headers are set here.' },
  { id: 'node-build', name: 'Node.js (build stage)', group: 'infrastructure', resolve: fixed(nodeImage, 'frontend/Dockerfile FROM'),
    role: 'Builds the frontend bundle in a container',
    why: 'npm ci runs against the committed lock file, then the dist folder is copied to nginx.' },
  { id: 'azure-openai', name: 'Azure OpenAI (optional embeddings)', group: 'optional',
    resolve: fixed(`embedding deployment ${embeddingDeployment}`, '.env.example'),
    role: 'Optional embedding provider',
    why: 'Never required. The default embedder is a deterministic hash, which is not semantic.' },
  { id: 'azure-aca', name: 'Azure Container Apps', group: 'optional',
    resolve: fixed('not deployed (deploy/azure only)', 'deploy/azure'),
    role: 'Target hosting for the containers',
    why: 'Described in the deploy folder. Nothing is deployed to Azure at this time.' },
  { id: 'playwright', name: 'Playwright', group: 'optional',
    resolve: fixed('not pinned in repo', 'no reference in backend/'),
    role: 'Browser end-to-end testing (planned)',
    why: 'Listed in the PRD stack. The repository does not pin or import it yet.' },
  { id: 'react', name: 'React', group: 'frontend', resolve: npm('react'),
    role: 'UI component library', why: 'Component model for the console, with hooks for data loading and state.' },
  { id: 'react-dom', name: 'React DOM', group: 'frontend', resolve: npm('react-dom'),
    role: 'Browser renderer for React', why: 'Mounts the app into the root element.' },
  { id: 'react-router', name: 'React Router', group: 'frontend', resolve: npm('react-router-dom'),
    role: 'Client-side routing for the console',
    why: 'BrowserRouter with an nginx try_files fallback serves deep links.' },
  { id: 'recharts', name: 'Recharts', group: 'frontend', resolve: npm('recharts'),
    role: 'Charts for the dashboard', why: 'Declarative charts built on React and SVG.' },
  { id: 'vite', name: 'Vite', group: 'frontend-build', resolve: npm('vite'),
    role: 'Dev server and production bundler',
    why: 'The dev proxy maps /api to the API on port 8042 and strips the prefix.' },
  { id: 'vite-react', name: '@vitejs/plugin-react', group: 'frontend-build', resolve: npm('@vitejs/plugin-react'),
    role: 'React fast refresh and JSX transform', why: 'Used by Vite for the React build.' },
  { id: 'typescript', name: 'TypeScript', group: 'frontend-build', resolve: npm('typescript'),
    role: 'Static typing in strict mode', why: 'Types for API shapes catch contract drift at build time.' },
  { id: 'vitest', name: 'Vitest', group: 'frontend-test', resolve: npm('vitest'),
    role: 'Unit test runner', why: 'Runs the tests in frontend/tests, including the Knowledge Base contract checks.' },
  { id: 'jsdom', name: 'jsdom', group: 'frontend-test', resolve: npm('jsdom'),
    role: 'DOM environment for tests', why: 'Lets components render inside Vitest without a browser.' },
  { id: 'testing-library-react', name: '@testing-library/react', group: 'frontend-test', resolve: npm('@testing-library/react'),
    role: 'Component testing helpers', why: 'Queries by role and label keep tests aligned with accessibility.' },
  { id: 'testing-library-jest-dom', name: '@testing-library/jest-dom', group: 'frontend-test', resolve: npm('@testing-library/jest-dom'),
    role: 'DOM matchers', why: 'Assertions such as toBeInTheDocument.' },
  { id: 'testing-library-user-event', name: '@testing-library/user-event', group: 'frontend-test', resolve: npm('@testing-library/user-event'),
    role: 'Realistic user interaction in tests', why: 'Simulates typing and clicks.' },
];

const tools = TOOL_DEFS.map(({ resolve, ...rest }) => ({ ...rest, ...resolve() }));

// ---------------------------------------------------------------- code excerpts
// Each anchor is an exact substring of a line in the source file. The first matching line starts
// the excerpt; it runs until the next top-level (zero-indent) line or maxLines, whichever is first.
const EXCERPT_DEFS = [
  { id: 'main', group: 'request-flow', title: 'Application factory and router wiring', file: 'backend/app/main.py',
    anchor: 'def create_app() -> FastAPI:', maxLines: 30 },
  { id: 'deps', group: 'request-flow', title: 'Principal and headers (deps.py)', file: 'backend/app/api/deps.py',
    anchor: 'IdempotencyKeyHeader = ', maxLines: 8 },
  { id: 'auth', group: 'request-flow', title: 'Dev token issuer (core/auth.py)', file: 'backend/app/core/auth.py',
    anchor: 'def issue_dev_token(', maxLines: 20 },
  { id: 'config', group: 'request-flow', title: 'Fail-closed runtime checks (core/config.py)', file: 'backend/app/core/config.py',
    anchor: 'def validate_for_runtime(self) -> None:', maxLines: 18 },
  { id: 'orchestrator', group: 'request-flow', title: 'Workflow node wrapper (workflows/orchestrator.py)', file: 'backend/app/workflows/orchestrator.py',
    anchor: 'def _node(name: str', maxLines: 30 },
  { id: 'analysis', group: 'request-flow', title: 'Impact run service (services/analysis_service.py)', file: 'backend/app/services/analysis_service.py',
    anchor: 'async def run_impact(', maxLines: 24 },
  { id: 'submit-route', group: 'request-flow', title: 'Submit route with headers (api/routes_procurement.py)', file: 'backend/app/api/routes_procurement.py',
    anchor: 'async def submit(proposal_id', maxLines: 16 },
  { id: 'submit-service', group: 'request-flow', title: 'Idempotent submit (services/procurement_service.py)', file: 'backend/app/services/procurement_service.py',
    anchor: 'async def submit(session', maxLines: 40 },
  { id: 'agent-base', group: 'agent', title: 'agents/base.py: typed output contract', file: 'backend/app/agents/base.py',
    anchor: 'class AgentOutput(BaseModel):', maxLines: 16 },
  { id: 'agent-entity', group: 'agent', title: 'agents/entity_resolution_agent.py', file: 'backend/app/agents/entity_resolution_agent.py',
    anchor: 'def resolve(query: str', maxLines: 30 },
  { id: 'agent-graph', group: 'agent', title: 'agents/graph_construction_agent.py', file: 'backend/app/agents/graph_construction_agent.py',
    anchor: 'def validate_edges(', maxLines: 30 },
  { id: 'agent-risk', group: 'agent', title: 'agents/risk_signal_agent.py', file: 'backend/app/agents/risk_signal_agent.py',
    anchor: 'def classify(title: str', maxLines: 30 },
  { id: 'agent-impact', group: 'agent', title: 'agents/impact_analysis_agent.py', file: 'backend/app/agents/impact_analysis_agent.py',
    anchor: 'def analyze(origin: PathStep', maxLines: 30 },
  { id: 'agent-scenario', group: 'agent', title: 'agents/scenario_planner_agent.py', file: 'backend/app/agents/scenario_planner_agent.py',
    anchor: 'def plan(component_key: str', maxLines: 34 },
  { id: 'agent-procurement', group: 'agent', title: 'agents/procurement_action_agent.py', file: 'backend/app/agents/procurement_action_agent.py',
    anchor: 'def draft_reroute(', maxLines: 28 },
  { id: 'tool-registry', group: 'tool', title: 'tools/registry.py: allowlisted tool registry', file: 'backend/app/tools/registry.py',
    anchor: 'class ToolRegistry:', maxLines: 30 },
  { id: 'tool-graph', group: 'tool', title: 'tools/graph_tools.py: read-only graph tools', file: 'backend/app/tools/graph_tools.py',
    anchor: 'async def _impact(', maxLines: 20 },
  { id: 'tool-procurement', group: 'tool', title: 'tools/procurement_tools.py: gated submit tool', file: 'backend/app/tools/procurement_tools.py',
    anchor: 'async def _submit(', maxLines: 20 },
  { id: 'mcp-server', group: 'mcp', title: 'mcp_server/server.py: FastMCP server entry point', file: 'mcp_server/server.py',
    anchor: 'mcp = FastMCP(', maxLines: 14 },
  { id: 'mcp-procurement', group: 'mcp', title: 'mcp_server/procurement_tools.py: gated submit tool', file: 'mcp_server/procurement_tools.py',
    anchor: 'async def mitigation_submit(', maxLines: 12 },
];

function fileExcerpt(def) {
  const abs = repoPath(...def.file.split('/'));
  if (def.optionalDirectory) {
    const entries = existsSync(abs) && statSync(abs).isDirectory() ? readdirSync(abs).filter((f) => !f.startsWith('.')) : [];
    if (entries.length === 0) {
      return { ...stripDef(def), status: 'missing', startLine: null, endLine: null, text: '',
        note: `${def.file}/ exists but is empty in this checkout, so no MCP server source is shown.` };
    }
    fail(`${def.file}/ now has files; add an anchor for the MCP server entry point to EXCERPT_DEFS.`);
  }
  if (!existsSync(abs)) fail(`excerpt source missing: ${def.file}`);
  const lines = read(abs).split(/\r?\n/);
  const start = lines.findIndex((line) => line.includes(def.anchor));
  if (start < 0) fail(`anchor not found in ${def.file}: "${def.anchor}"`);
  let end = start;
  for (let i = start + 1; i < lines.length && i - start < def.maxLines; i++) {
    const line = lines[i];
    if (line.length > 0 && !/^\s/.test(line) && !/^[)\]}]/.test(line)) break; // next top-level statement
    end = i;
  }
  return { ...stripDef(def), status: 'ok', startLine: start + 1, endLine: end + 1,
    text: lines.slice(start, end + 1).join('\n') };
}

function stripDef({ id, group, title, file }) {
  return { id, group, title, file };
}

const excerpts = EXCERPT_DEFS.map(fileExcerpt);

// ---------------------------------------------------------------- write
mkdirSync(OUT_DIR, { recursive: true });
const toolsOut = {
  sources: {
    requirementsLock: hasRequirementsLock ? 'backend/requirements.lock' : null,
    pyproject: 'backend/pyproject.toml',
    packageLock: 'frontend/package-lock.json',
  },
  tools,
};
writeFileSync(path.join(OUT_DIR, 'tools.json'), `${JSON.stringify(toolsOut, null, 2)}\n`);
writeFileSync(path.join(OUT_DIR, 'excerpts.json'), `${JSON.stringify({ excerpts }, null, 2)}\n`);
console.log(`[build-knowledge] wrote ${tools.length} tools (${hasRequirementsLock ? 'requirements.lock' : 'pyproject pinned ranges for Python'}) and ${excerpts.length} excerpts`);
