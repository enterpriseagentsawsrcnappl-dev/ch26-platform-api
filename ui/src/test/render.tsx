import type { ReactElement } from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { TOKEN_KEY, USER_KEY } from '../api/client';
import type { Principal } from '../api/types';
import { AuthProvider } from '../auth/AuthContext';

export const ALICE: Principal = {
  user_id: '00000000-0000-4000-8000-000000000001',
  username: 'alice',
  tenant_id: '00000000-0000-4000-8000-0000000000aa',
  roles: ['platform_admin'],
  permissions: [
    'agents:read', 'agents:write', 'agents:delete',
    'tools:read', 'tools:write', 'tools:delete',
    'knowledge:read', 'knowledge:write', 'knowledge:delete',
    'runs:read', 'runs:write', 'runs:delete',
    'users:read', 'users:write', 'users:delete',
  ],
  clearance: ['public', 'internal', 'confidential', 'restricted'],
};

/** Puts a signed-in session into sessionStorage, the same place login writes it. */
export function seedSession(user: Principal, token = 'test-token'): void {
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(USER_KEY, JSON.stringify(user));
}

export interface RenderOptions {
  /** Initial URL. */
  route?: string;
  /** Route pattern the element is mounted on. Defaults to every path. */
  path?: string;
  /** When set, the session is seeded before render. */
  user?: Principal | null;
}

/** Renders a page inside the same providers the app uses, with a router at `route`. */
export function renderWithProviders(ui: ReactElement, opts: RenderOptions = {}) {
  if (opts.user) seedSession(opts.user);
  return render(
    <MemoryRouter initialEntries={[opts.route ?? '/']}>
      <AuthProvider>
          <Routes>
            <Route path={opts.path ?? '*'} element={ui} />
          </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}
