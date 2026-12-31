import { render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import App from './App';
import { AuthProvider } from './auth/AuthContext';
import { LEARN_ITEM, NAV_GROUPS } from './components/AppShell';
import fixture from './test/openapi.fixture.json';
import { mockFetch } from './test/fetchMock';

function renderAt(route: string) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

const HEALTH: Parameters<typeof mockFetch>[0] = [
  ['GET', '/health/live', { status: 'ok' }],
  ['GET', '/health/ready', { status: 'ok', checks: { store: 'ok' } }],
  ['GET', '/openapi.json', fixture],
];

describe('left menu', () => {
  it('lists Overview, API reference, the four Knowledge Base items, and Check My Understanding last', () => {
    const labels = NAV_GROUPS.flatMap((g) => g.items.map((i) => i.label));
    expect(labels).toEqual(['Overview', 'API reference', 'Term glossary', 'About this Project', 'Tools & Frameworks', 'Code explainer']);
    expect(LEARN_ITEM.label).toBe('Check My Understanding');
  });

  it('renders the menu with Check My Understanding in the footer', () => {
    mockFetch(HEALTH);
    renderAt('/');
    const nav = screen.getByRole('navigation', { name: 'Main navigation' });
    const knowledge = within(nav).getByRole('list', { name: 'Knowledge Base' });
    expect(within(knowledge).getAllByRole('link')).toHaveLength(4);
    const footer = document.querySelector('.nav-footer') as HTMLElement;
    expect(within(footer).getByRole('link', { name: /Check My Understanding/ })).toBeTruthy();
  });
});

describe('routing', () => {
  it.each([
    ['/', 'Control-plane overview'],
    ['/api', 'API reference'],
    ['/knowledge/glossary', 'terms from this API'],
    ['/knowledge/about', 'Purpose'],
    ['/knowledge/tools', 'What the project is built from'],
    ['/knowledge/code', 'Code layout, file by file'],
    ['/learn', 'Check My Understanding'],
  ])('renders the page for %s', async (route, text) => {
    mockFetch(HEALTH);
    renderAt(route);
    await waitFor(() => expect(screen.getAllByText(new RegExp(text)).length).toBeGreaterThan(0));
  });

  it('sends /knowledge to the glossary tab', async () => {
    mockFetch(HEALTH);
    renderAt('/knowledge');
    await screen.findByText(/terms from this API/);
  });

  it('shows the not-found page for an unknown path', async () => {
    mockFetch(HEALTH);
    renderAt('/no/such/page');
    expect(screen.getByText('Page not found')).toBeTruthy();
  });
});
