import { describe, expect, it } from 'vitest';
import fixture from '../test/openapi.fixture.json';
import type { OpenApiDocument } from '../api/types';
import { filterOperations, flattenOperations, groupByTag, requestSchemaName, responseSchemaNames } from './openapi';

const doc = fixture as OpenApiDocument;

describe('openapi helpers on the real document', () => {
  it('flattens every path and method into one operation each (29 for ch26)', () => {
    const ops = flattenOperations(doc);
    expect(ops).toHaveLength(29);
    expect(new Set(ops.map((o) => `${o.method} ${o.path}`)).size).toBe(29);
  });

  it('names request and response models from $ref', () => {
    const ops = flattenOperations(doc);
    const create = ops.find((o) => o.method === 'POST' && o.path === '/v1/agents');
    expect(create && requestSchemaName(create.op)).toBe('AgentIn');
    expect(create && responseSchemaNames(create.op)['201']).toBe('AgentOut');
    const del = ops.find((o) => o.method === 'DELETE' && o.path === '/v1/agents/{agent_id}');
    expect(del && requestSchemaName(del.op)).toBeNull();
  });

  it('keeps the tag order of the document when grouping', () => {
    const groups = groupByTag(flattenOperations(doc), (doc.tags ?? []).map((t) => t.name));
    expect(groups.map(([tag]) => tag)).toEqual(['Health', 'Identity', 'Agents', 'Runs', 'Tools', 'Knowledge sources', 'Users']);
  });

  it('filters by summary and method, case-insensitively', () => {
    const ops = flattenOperations(doc);
    expect(filterOperations(ops, 'CANCEL').map((o) => o.path)).toContain('/v1/runs/{run_id}');
    expect(filterOperations(ops, '  ')).toHaveLength(29);
  });
});
