import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, buildUrl, clearToken, formatApiError, getToken, isForbidden, parseErrorBody, setToken, TOKEN_KEY, UNAUTHORIZED_EVENT } from './client';
import { mockFetch, reply } from '../test/fetchMock';

afterEach(() => clearToken());

describe('client helpers', () => {
  it('builds URLs with only defined query values', () => {
    expect(buildUrl('/v1/agents')).toBe('/v1/agents');
    expect(buildUrl('/v1/agents', { limit: 5, cursor: undefined, status: '', active: false })).toBe('/v1/agents?limit=5&active=false');
  });

  it('formats an ApiError with its code and trace id', () => {
    const err = parseErrorBody(403, { code: 'FORBIDDEN', message: 'Role lacks it' }, 'trace-abc12345');
    expect(err).toBeInstanceOf(ApiError);
    expect(formatApiError(err)).toBe('Role lacks it (FORBIDDEN) [trace_id: trace-abc12345]');
    expect(isForbidden(err)).toBe(true);
  });

  it('falls back to the status line for a non-JSON error body', () => {
    const err = parseErrorBody(502, 'gateway text', null);
    expect(err.message).toBe('Request failed with status 502');
    expect(err.traceId).toBeNull();
    expect(formatApiError(new Error('boom'))).toBe('boom');
    expect(formatApiError('x')).toBe('Unexpected error');
  });

  it('stores the token in sessionStorage only', () => {
    setToken('secret-token');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('secret-token');
    expect(getToken()).toBe('secret-token');
    clearToken();
    expect(getToken()).toBeNull();
  });
});

describe('api()', () => {
  it('sends the bearer token and returns the JSON body', async () => {
    setToken('t1');
    const f = mockFetch([['GET', '/v1/tools', { items: [], next_cursor: null }]]);
    await expect(api('/v1/tools')).resolves.toEqual({ items: [], next_cursor: null });
    expect(f.to('GET', '/v1/tools')[0].headers.authorization).toBe('Bearer t1');
  });

  it('omits the token when auth is false', async () => {
    setToken('t1');
    const f = mockFetch([['GET', '/health/live', { status: 'ok' }]]);
    await api('/health/live', { auth: false });
    expect(f.to('GET', '/health/live')[0].headers.authorization).toBeUndefined();
  });

  it('announces a 401 so the session can end, and throws the envelope', async () => {
    mockFetch([['GET', '/v1/agents', reply({ code: 'UNAUTHENTICATED', message: 'A bearer token is required' }, 401, { 'X-Trace-Id': 'trace-zzzz9999' })]]);
    const onUnauthorized = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    try {
      await expect(api('/v1/agents')).rejects.toMatchObject({ status: 401, code: 'UNAUTHENTICATED', traceId: 'trace-zzzz9999' });
      expect(onUnauthorized).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    }
  });

  it('does not announce a 401 for the login call itself', async () => {
    mockFetch([['POST', '/v1/auth/login', reply({ code: 'UNAUTHENTICATED', message: 'Bad' }, 401)]]);
    const onUnauthorized = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    try {
      await expect(api('/v1/auth/login', { method: 'POST', body: { username: 'x', password: 'y' }, auth: false })).rejects.toBeInstanceOf(ApiError);
      expect(onUnauthorized).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    }
  });
});
