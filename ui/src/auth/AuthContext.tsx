import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, clearToken, getToken, setToken, USER_KEY, UNAUTHORIZED_EVENT } from '../api/client';
import type { Principal, TokenOut } from '../api/types';

interface AuthValue {
  user: Principal | null;
  /** Exchanges username and password for a token, then loads the principal from /v1/auth/me. */
  login: (username: string, password: string) => Promise<Principal>;
  logout: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

function readStoredUser(): Principal | null {
  try {
    const raw = sessionStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as Principal) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Principal | null>(() => (getToken() ? readStoredUser() : null));

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const token = await api<TokenOut>('/v1/auth/login', { method: 'POST', body: { username, password }, auth: false });
    setToken(token.access_token);
    const me = await api<Principal>('/v1/auth/me');
    sessionStorage.setItem(USER_KEY, JSON.stringify(me));
    setUser(me);
    return me;
  }, []);

  // A 401 from any call means the token is gone: drop the session.
  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, logout);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, logout);
  }, [logout]);

  const value = useMemo<AuthValue>(() => ({ user, login, logout }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
