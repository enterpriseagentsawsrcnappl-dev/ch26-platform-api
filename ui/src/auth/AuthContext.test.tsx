import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';
import { AuthProvider, useAuth } from './AuthContext';
import { mockFetch, reply } from '../test/fetchMock';
import { ALICE } from '../test/render';
import { TOKEN_KEY, UNAUTHORIZED_EVENT, USER_KEY } from '../api/client';

const wrapper = ({ children }: { children: ReactNode }) => <AuthProvider>{children}</AuthProvider>;

describe('AuthProvider', () => {
  it('logs in, stores the token and loads the principal from /v1/auth/me', async () => {
    mockFetch([
      ['POST', '/v1/auth/login', { access_token: 'tok-1', token_type: 'bearer', expires_in: 3600 }],
      ['GET', '/v1/auth/me', ALICE],
    ]);
    const { result } = renderHook(() => useAuth(), { wrapper });
    expect(result.current.user).toBeNull();
    await act(async () => {
      await result.current.login('alice', 'pw');
    });
    expect(result.current.user?.username).toBe('alice');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('tok-1');
    expect(JSON.parse(sessionStorage.getItem(USER_KEY) ?? '{}').username).toBe('alice');
  });

  it('clears the session on logout and on an unauthorized event', async () => {
    sessionStorage.setItem(TOKEN_KEY, 'tok-2');
    sessionStorage.setItem(USER_KEY, JSON.stringify(ALICE));
    const { result } = renderHook(() => useAuth(), { wrapper });
    expect(result.current.user?.username).toBe('alice');
    act(() => result.current.logout());
    expect(result.current.user).toBeNull();
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();

    sessionStorage.setItem(TOKEN_KEY, 'tok-3');
    sessionStorage.setItem(USER_KEY, JSON.stringify(ALICE));
    const again = renderHook(() => useAuth(), { wrapper });
    await waitFor(() => expect(again.result.current.user).not.toBeNull());
    act(() => {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    });
    expect(again.result.current.user).toBeNull();
  });

  it('refuses to be used outside the provider', () => {
    expect(() => renderHook(() => useAuth())).toThrow('useAuth must be used inside AuthProvider');
  });

  it('keeps no principal when the stored user is not valid JSON', () => {
    sessionStorage.setItem(TOKEN_KEY, 'tok-4');
    sessionStorage.setItem(USER_KEY, '{not json');
    const { result } = renderHook(() => useAuth(), { wrapper });
    expect(result.current.user).toBeNull();
  });

  it('surfaces a failed login without storing anything', async () => {
    mockFetch([['POST', '/v1/auth/login', reply({ code: 'UNAUTHENTICATED', message: 'Invalid username or password' }, 401)]]);
    const { result } = renderHook(() => useAuth(), { wrapper });
    await expect(result.current.login('alice', 'wrong')).rejects.toThrow('Invalid username or password');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
  });
});
