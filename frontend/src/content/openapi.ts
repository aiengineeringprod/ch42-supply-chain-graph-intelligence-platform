/** Pure helpers that turn an OpenAPI 3 document (served at /api/openapi.json) into reference rows. */

export interface OpenApiSchema {
  $ref?: string;
  type?: string;
  format?: string;
  enum?: unknown[];
  items?: OpenApiSchema;
  properties?: Record<string, OpenApiSchema>;
  required?: string[];
  minimum?: number;
}

export interface OpenApiOperation {
  summary?: string;
  tags?: string[];
  security?: unknown[];
  requestBody?: { content?: Record<string, { schema?: OpenApiSchema }> };
  responses?: Record<string, { description?: string }>;
  parameters?: { name: string; in: string; required?: boolean }[];
}

export interface OpenApiDoc {
  paths: Record<string, Record<string, OpenApiOperation | undefined>>;
  components?: { schemas?: Record<string, OpenApiSchema> };
}

export interface OperationRow {
  method: string;
  path: string;
  summary: string;
  tags: string[];
  auth: 'Bearer' | 'none';
  requestBody: string;
  responses: string[];
  curl: string;
}

/** Routes that do not need a token. Everything else is treated as Bearer-protected. */
export const PUBLIC_PATHS = new Set(['/healthz', '/readyz', '/metrics', '/v1/auth/dev-token']);

export const METHODS = ['get', 'post', 'put', 'delete'] as const;

const BASE = 'http://localhost:3042/api';

function refName(schema: OpenApiSchema | undefined): string | null {
  if (!schema) return null;
  if (schema.$ref) return schema.$ref.split('/').pop() ?? null;
  if (schema.type === 'array' && schema.items) return `${refName(schema.items) ?? 'item'}[]`;
  return null;
}

function sampleValue(schema: OpenApiSchema | undefined): unknown {
  if (!schema) return null;
  if (schema.enum && schema.enum.length > 0) return schema.enum[0];
  switch (schema.type) {
    case 'string':
      if (schema.format === 'uuid') return '00000000-0000-0000-0000-000000000000';
      if (schema.format === 'date-time') return '2026-01-01T00:00:00Z';
      return 'example';
    case 'integer':
      return schema.minimum ?? 1;
    case 'number':
      return 0.5;
    case 'boolean':
      return true;
    case 'array':
      return [];
    case 'object':
      return {};
    default:
      return null;
  }
}

/** Builds a minimal example body from the required properties of the referenced schema. */
export function exampleBody(doc: OpenApiDoc, schema: OpenApiSchema | undefined): unknown {
  if (!schema) return null;
  const resolved = schema.$ref ? doc.components?.schemas?.[schema.$ref.split('/').pop() ?? ''] : schema;
  if (!resolved?.properties) return sampleValue(resolved);
  const required = resolved.required ?? Object.keys(resolved.properties);
  const out: Record<string, unknown> = {};
  for (const key of required) out[key] = sampleValue(resolved.properties[key]);
  return out;
}

/** curl example generated from the path. Path parameters become <placeholders>. */
export function curlFor(method: string, path: string, auth: 'Bearer' | 'none', body: unknown): string {
  const filled = path.replace(/\{([^}]+)\}/g, '<$1>');
  const parts = [`curl -sS -X ${method.toUpperCase()} "${BASE}${filled}"`, '-H "Accept: application/json"'];
  if (auth === 'Bearer') parts.push('-H "Authorization: Bearer $TOKEN"');
  if (body !== null && body !== undefined) {
    parts.push('-H "Content-Type: application/json"');
    parts.push(`-d '${JSON.stringify(body)}'`);
  }
  return parts.join(' ');
}

export function buildOperationRows(doc: OpenApiDoc): OperationRow[] {
  const rows: OperationRow[] = [];
  for (const path of Object.keys(doc.paths).sort()) {
    const item = doc.paths[path] ?? {};
    for (const method of METHODS) {
      const op = item[method];
      if (!op) continue;
      const auth: 'Bearer' | 'none' = PUBLIC_PATHS.has(path) ? 'none' : 'Bearer';
      const content = op.requestBody?.content?.['application/json']?.schema;
      const bodyName = refName(content) ?? '';
      const body = method === 'get' || method === 'delete' ? null : exampleBody(doc, content);
      rows.push({
        method: method.toUpperCase(),
        path,
        summary: op.summary ?? '',
        tags: op.tags ?? [],
        auth,
        requestBody: bodyName,
        responses: Object.keys(op.responses ?? {}).sort(),
        curl: curlFor(method, path, auth, body),
      });
    }
  }
  return rows;
}
