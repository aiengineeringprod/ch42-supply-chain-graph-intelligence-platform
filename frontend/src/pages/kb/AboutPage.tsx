export function AboutPage() {
  return (
    <section className="kb-prose" aria-labelledby="about-title">
      <h1 id="about-title">About this Project</h1>
      <h2>Purpose</h2>
      <p>
        The Supply Chain Graph Intelligence Platform is the companion project for Chapter 42 of the book. It shows how a
        supply-chain graph in PostgreSQL, a set of typed agents, a LangGraph workflow and a human approval gate can work together.
        The point is the design: bounded analysis, evidence on every output, and no action without a human decision.
      </p>
      <h2>Chapter link</h2>
      <p>
        Chapter 42: Supply Chain Graph Intelligence Platform, in the Architecting Intelligent Agents volume. The project files live under
        prds/projects/supply-chain-graph-intelligence-platform in the book package.
      </p>
      <h2>Scope</h2>
      <ul>
        <li>Graph snapshots of suppliers, components, facilities, routes, ports, products, purchase orders and shipments.</li>
        <li>Risk intake, bounded impact propagation, and what-if supplier scenarios with explicit constraint checks.</li>
        <li>A primary LangGraph workflow with checkpoints, node timeouts and a human review step.</li>
        <li>Mitigation proposals, an approval gate with single-use tokens, and an idempotent ERP submit against a sandbox.</li>
        <li>Document ingestion into pgvector and an append-only audit trail.</li>
      </ul>
      <h2>Non-goals</h2>
      <ul>
        <li>It does not connect to a real ERP. Submits go to a sandbox adapter with fault injection.</li>
        <li>It does not let a language model decide, approve or submit anything.</li>
        <li>It does not provide a full identity provider. The dev issuer is a demo convenience only.</li>
        <li>It is not a forecasting or optimisation engine.</li>
      </ul>
      <h2>What is and is not production-ready</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Area</th>
            <th scope="col">Status</th>
            <th scope="col">Notes</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Data</td>
            <td>Demo only</td>
            <td>All data is synthetic fixtures. No customer or supplier data is used.</td>
          </tr>
          <tr>
            <td>ERP integration</td>
            <td>Not production</td>
            <td>There is no real ERP connector. ERP_WRITE_MODE must be disabled in production until an approved connector exists.</td>
          </tr>
          <tr>
            <td>Azure hosting</td>
            <td>Not deployed</td>
            <td>The Azure Container Apps material describes a target. Nothing is deployed.</td>
          </tr>
          <tr>
            <td>Embeddings</td>
            <td>Not semantic</td>
            <td>The default hash embedder is deterministic for tests. Azure OpenAI embeddings are optional and not required.</td>
          </tr>
          <tr>
            <td>Authentication</td>
            <td>Demo issuer</td>
            <td>The dev token issuer is refused when APP_ENV=production. Production needs a validated OIDC issuer.</td>
          </tr>
          <tr>
            <td>Rate limiting</td>
            <td>In process</td>
            <td>The limiter is in process and does not share state across replicas.</td>
          </tr>
        </tbody>
      </table>
      <h2>Safety boundaries</h2>
      <ul>
        <li>Tenant isolation: every query is scoped to the tenant in the verified token.</li>
        <li>Bounded traversal: depth is capped from 1 to 6 with row limits.</li>
        <li>LLM output is advisory. It carries evidence and confidence, and it cannot create approvals or submits.</li>
        <li>Approval tokens are single-use, shown once, and bound to the exact action.</li>
        <li>Submits require an Idempotency-Key. An unknown_outcome is reconciled, never retried blindly.</li>
        <li>Untrusted content such as notices and documents is stored and analysed as data, never executed.</li>
        <li>Audit events are append-only. Errors are RFC 9457 problem details with a correlation id.</li>
      </ul>
    </section>
  );
}
