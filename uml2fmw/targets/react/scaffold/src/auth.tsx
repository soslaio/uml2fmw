// Signed-in user, permissions and sign in/out.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { request, setCsrfToken, setUnauthorizedHandler } from './api';

export type Action = 'view' | 'create' | 'update' | 'delete';

export interface CurrentUser {
  id: number;
  username: string;
  full_name: string;
  email: string;
  roles: string[];
  is_admin: boolean;
  /** Actions allowed on each resource (model key). */
  permissions: Record<string, Action[]>;
  csrf_token: string;
}

interface AuthState {
  user: CurrentUser | null;
  /** True until the first /api/auth/me answer. */
  loading: boolean;
  /** Set when the session ended by itself (expired, signed out elsewhere). */
  expired: boolean;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  can: (resource: string, action: Action) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [expired, setExpired] = useState(false);
  const signedIn = useRef(false);

  const accept = useCallback((current: CurrentUser | null) => {
    setCsrfToken(current?.csrf_token ?? '');
    signedIn.current = current !== null;
    setUser(current);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (signedIn.current) {
        setExpired(true);
      }
      accept(null);
    });
    request<CurrentUser>('/api/auth/me')
      .then(accept)
      .catch(() => accept(null))
      .finally(() => setLoading(false));
  }, [accept]);

  const value = useMemo<AuthState>(() => ({
    user,
    loading,
    expired,
    signIn: async (username, password) => {
      const current = await request<CurrentUser>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      setExpired(false);
      accept(current);
    },
    signOut: async () => {
      try {
        await request<void>('/api/auth/logout', { method: 'POST' });
      } finally {
        accept(null);
      }
    },
    can: (resource, action) => Boolean(user && (user.is_admin || user.permissions[resource]?.includes(action))),
  }), [user, loading, expired, accept]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) {
    throw new Error('useAuth must be used inside <AuthProvider>.');
  }
  return state;
}
