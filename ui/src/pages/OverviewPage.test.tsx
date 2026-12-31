import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { OverviewPage } from './OverviewPage';
import { mockFetch, reply } from '../test/fetchMock';
import { ALICE, renderWithProviders } from '../test/render';
import { TOKEN_KEY } from '../api/client';

const agents = { items: [{ id: 'a1', name: 'research-assistant', status: 'active', description: '', version: 1 }, { id: 'a2', name: 'triage', status: 'draft', description: '', version: 1 }], next_cursor: null };
const runs = { items: [{ id: 'r1', agent_id: 'a1', status: 'succeeded', error_code: null }], next_cursor: null };
const tools = { items: [{ id: 't1', name: 'knowledge.search', enabled: true, required_permissions: [] }, { id: 't2', name: 'payment.refund', enabled: false, required_permissions: [] }], next_cursor: null };
const sources = { items: [{ id: 's1', name: 'FAQ', classification: 'public' }], next_cursor: null };
const users = { items: [{ id: 'u1', username: 'alice', roles: ['platform_admin'] }], next_cursor: null };

describe('OverviewPage', () => {
  it('shows liveness and readiness without a token, and asks for sign-in', async () => {
    mockFetch([
      ['GET', '/health/live', { status: 'ok' }],
      ['GET', '/health/ready', { status: 'ok', checks: { store: 'ok', environment: 'local' } }],
    ]);
    renderWithProviders(<OverviewPage />);
    await screen.findByText('live');
    expect(screen.getByText('ok')).toBeTruthy();
    expect(screen.getByRole('form', { name: 'Sign in' })).toBeTruthy();
    expect(screen.getAllByText(/Sign in to see counts/).length).toBeGreaterThan(0);
  });

  it('shows degraded readiness when the store is down (503 with a body)', async () => {
    mockFetch([
      ['GET', '/health/live', { status: 'ok' }],
      ['GET', '/health/ready', reply({ status: 'degraded', checks: { store: 'unavailable', environment: 'local' } }, 503)],
    ]);
    renderWithProviders(<OverviewPage />);
    await screen.findByText('degraded');
    expect(screen.getByText(/store: n\/a/)).toBeTruthy();
  });

  it('signs in and loads live counts for each resource the role may read', async () => {
    mockFetch([
      ['GET', '/health/live', { status: 'ok' }],
      ['GET', '/health/ready', { status: 'ok', checks: { store: 'ok' } }],
      ['POST', '/v1/auth/login', { access_token: 'tok-ov', token_type: 'bearer', expires_in: 3600 }],
      ['GET', '/v1/auth/me', ALICE],
      ['GET', '/v1/agents', agents],
      ['GET', '/v1/runs', runs],
      ['GET', '/v1/tools', tools],
      ['GET', '/v1/knowledge-sources', sources],
      ['GET', '/v1/users', users],
    ]);
    renderWithProviders(<OverviewPage />);
    await screen.findByText('live');
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'alice' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'pw' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => expect(screen.getByRole('region', { name: 'Agents' }).textContent).toContain('2'));
    expect(screen.getByRole('region', { name: 'Tools' }).textContent).toContain('1 (50%)');
    expect(screen.getByRole('region', { name: 'Users' }).textContent).toContain('1');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('tok-ov');
  });

  it('shows a refused list as not available for the role', async () => {
    const reader = { ...ALICE, roles: ['sre'], permissions: ['agents:read'] };
    mockFetch([
      ['GET', '/health/live', { status: 'ok' }],
      ['GET', '/health/ready', { status: 'ok', checks: { store: 'ok' } }],
      ['GET', '/v1/agents', agents],
    ]);
    renderWithProviders(<OverviewPage />, { user: reader });
    await waitFor(() => expect(screen.getByRole('region', { name: 'Agents' }).textContent).toContain('2'));
    expect(screen.getByRole('region', { name: 'Users' }).textContent).toContain('Not available for this role (users:read)');
  });

  it('shows a failed sign-in message', async () => {
    mockFetch([
      ['GET', '/health/live', { status: 'ok' }],
      ['GET', '/health/ready', { status: 'ok', checks: { store: 'ok' } }],
      ['POST', '/v1/auth/login', reply({ code: 'UNAUTHENTICATED', message: 'Invalid username or password' }, 401, { 'X-Trace-Id': 'trace-cccc3333' })],
    ]);
    renderWithProviders(<OverviewPage />);
    await screen.findByText('live');
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'alice' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'nope' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await screen.findByRole('alert');
    expect(screen.getByRole('alert').textContent).toContain('Invalid username or password (UNAUTHENTICATED) [trace_id: trace-cccc3333]');
  });
});
