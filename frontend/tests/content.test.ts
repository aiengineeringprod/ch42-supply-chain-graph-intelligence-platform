import { describe, expect, it } from 'vitest';
import excerptsJson from '../src/generated/excerpts.json';
import { buildOperationRows, curlFor, exampleBody, type OpenApiDoc } from '../src/content/openapi';
import { layoutLayers } from '../src/components/graphLayout';

describe('generated code excerpts', () => {
  it('contains a real excerpt for every agent file and never an empty snippet for an ok status', () => {
    const agents = excerptsJson.excerpts.filter((e) => e.group === 'agent');
    expect(agents.length).toBeGreaterThanOrEqual(7);
    for (const e of excerptsJson.excerpts) {
      if (e.status === 'ok') expect(e.text.length).toBeGreaterThan(0);
    }
  });
});

describe('OpenAPI reference helpers', () => {
  const doc: OpenApiDoc = {
    paths: {
      '/healthz': { get: { summary: 'Liveness', tags: ['operations'], responses: { '200': {} } } },
      '/v1/approvals/{approval_id}/decision': {
        post: {
          summary: 'Decide',
          tags: ['procurement'],
          requestBody: { content: { 'application/json': { schema: { $ref: '#/components/schemas/ApprovalDecisionIn' } } } },
          responses: { '201': {}, '422': {} },
        },
      },
    },
    components: {
      schemas: {
        ApprovalDecisionIn: {
          type: 'object',
          required: ['decision', 'reason'],
          properties: { decision: { type: 'string', enum: ['approve', 'reject'] }, reason: { type: 'string' } },
        },
      },
    },
  };

  it('marks health as public and other routes as Bearer, with a body name and curl', () => {
    const rows = buildOperationRows(doc);
    const health = rows.find((r) => r.path === '/healthz');
    const decide = rows.find((r) => r.path.endsWith('/decision'));
    expect(health?.auth).toBe('none');
    expect(decide?.auth).toBe('Bearer');
    expect(decide?.requestBody).toBe('ApprovalDecisionIn');
    expect(decide?.responses).toEqual(['201', '422']);
    expect(decide?.curl).toContain('-X POST');
    expect(decide?.curl).toContain('/v1/approvals/<approval_id>/decision');
    expect(decide?.curl).toContain('Authorization: Bearer $TOKEN');
  });

  it('builds an example body from required fields only', () => {
    const body = exampleBody(doc, { $ref: '#/components/schemas/ApprovalDecisionIn' });
    expect(body).toEqual({ decision: 'approve', reason: 'example' });
    expect(curlFor('get', '/healthz', 'none', null)).not.toContain('Authorization');
  });
});

describe('layered graph layout', () => {
  it('places sources left of their targets and is deterministic', () => {
    const nodes = [
      { id: 'a', key: 'SUP-001' },
      { id: 'b', key: 'CMP-100' },
      { id: 'c', key: 'PRD-DRV' },
    ];
    const edges = [
      { source: 'a', target: 'b' },
      { source: 'b', target: 'c' },
    ];
    const first = layoutLayers(nodes, edges);
    const second = layoutLayers(nodes, edges);
    expect(first.positions.get('a')?.layer).toBe(0);
    expect(first.positions.get('c')?.layer).toBe(2);
    expect(first.positions.get('c')?.x).toBeGreaterThan(first.positions.get('a')?.x ?? 0);
    expect([...first.positions.entries()]).toEqual([...second.positions.entries()]);
  });

  it('terminates on cyclic input', () => {
    const nodes = [
      { id: 'x', key: 'A' },
      { id: 'y', key: 'B' },
    ];
    const result = layoutLayers(nodes, [
      { source: 'x', target: 'y' },
      { source: 'y', target: 'x' },
    ]);
    expect(result.positions.size).toBe(2);
  });
});
