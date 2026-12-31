import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import fixture from '../test/openapi.fixture.json';
import { ApiReferencePage } from './ApiReferencePage';
import { mockFetch, reply } from '../test/fetchMock';
import { renderWithProviders } from '../test/render';

describe('ApiReferencePage', () => {
  it('renders every operation in the real openapi.json fixture, with Swagger link', async () => {
    mockFetch([['GET', '/openapi.json', fixture]]);
    const { container } = renderWithProviders(<ApiReferencePage />);
    await screen.findByText(/29 operations/);

    const rendered = [...container.querySelectorAll('.op-toggle')].map((b) => {
      const method = b.querySelector('.method')?.textContent;
      const path = b.querySelector('code')?.textContent;
      return `${method} ${path}`;
    });
    const expected: string[] = [];
    for (const [path, methods] of Object.entries(fixture.paths)) {
      for (const m of Object.keys(methods)) expected.push(`${m.toUpperCase()} ${path}`);
    }
    expect(rendered).toHaveLength(29);
    expect([...rendered].sort()).toEqual([...expected].sort());

    const swagger = screen.getByRole('link', { name: /Open Swagger UI/ });
    expect(swagger.getAttribute('href')).toBe('/docs');
  });

  it('shows request and response model names when an operation is opened', async () => {
    mockFetch([['GET', '/openapi.json', fixture]]);
    const { container } = renderWithProviders(<ApiReferencePage />);
    await screen.findByText(/29 operations/);
    const toggle = [...container.querySelectorAll('.op-toggle')].find((b) => b.textContent?.includes('/v1/agents') && b.querySelector('.method')?.textContent === 'POST');
    expect(toggle).toBeTruthy();
    fireEvent.click(toggle as Element);
    expect(screen.getByText('AgentIn')).toBeTruthy();
    expect(screen.getByText('201 AgentOut')).toBeTruthy();
  });

  it('filters operations as the user types', async () => {
    mockFetch([['GET', '/openapi.json', fixture]]);
    renderWithProviders(<ApiReferencePage />);
    await screen.findByText(/29 operations/);
    fireEvent.change(screen.getByLabelText('Filter operations'), { target: { value: 'knowledge' } });
    const section = screen.getByRole('region', { name: 'Knowledge sources operations' });
    expect(within(section).getAllByRole('button').length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText('Filter operations'), { target: { value: 'zz-no-match' } });
    expect(screen.getByText('No operations match')).toBeTruthy();
  });

  it('shows an error with a retry when the document cannot be loaded', async () => {
    mockFetch([['GET', '/openapi.json', reply({ code: 'X', message: 'Down' }, 503, { 'X-Trace-Id': 'trace-aaaa1111' })]]);
    renderWithProviders(<ApiReferencePage />);
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Down'));
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy();
  });

  it('sends a GET with the token from Try it, and shows the status and trace id', async () => {
    const fx = { ...fixture, paths: { '/v1/tools': fixture.paths['/v1/tools'] } } as typeof fixture;
    const f = mockFetch([
      ['GET', '/openapi.json', fx],
      ['GET', '/v1/tools', reply({ items: [], next_cursor: null }, 200, { 'X-Trace-Id': 'trace-bbbb2222' })],
    ]);
    sessionStorage.setItem('ch26-platform.token', 'tok-try');
    const { container } = renderWithProviders(<ApiReferencePage />);
    await waitFor(() => expect(container.querySelectorAll('.op-toggle').length).toBeGreaterThan(0));
    const toggle = [...container.querySelectorAll('.op-toggle')].find((b) => b.querySelector('.method')?.textContent === 'GET');
    fireEvent.click(toggle as Element);
    fireEvent.click(screen.getByRole('button', { name: 'Try it (GET with your token)' }));
    await screen.findByText(/HTTP 200 · trace trace-bbbb2222/);
    expect(f.to('GET', '/v1/tools')[0].headers.authorization).toBe('Bearer tok-try');
  });
});
