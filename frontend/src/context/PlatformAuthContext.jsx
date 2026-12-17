import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { platformApi, setUnauthorizedHandler } from '../services/api';

const PlatformAuthContext = createContext(null);

export function PlatformAuthProvider({ children }) {
  const [subUser, setSubUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(() => setSubUser(null), 'platform');
    return () => setUnauthorizedHandler(null, 'platform');
  }, []);

  useEffect(() => {
    let cancelled = false;
    platformApi
      .fetchMe()
      .then((res) => {
        if (!cancelled) {
          setSubUser(res?.user || null);
        }
      })
      .catch(() => {
        if (!cancelled) setSubUser(null);
      })
      .finally(() => {
        if (!cancelled) setAuthLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (identifier, password, rememberMe = false) => {
    const res = await platformApi.login({ identifier, password, rememberMe });
    setSubUser(res?.user || null);
    return res?.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await platformApi.logout();
    } finally {
      setSubUser(null);
    }
  }, []);

  const permissions = useMemo(() => subUser?.permissions || [], [subUser]);

  const hasPermission = useCallback(
    (code) => permissions.includes(code),
    [permissions]
  );

  const value = useMemo(
    () => ({
      subUser,
      authLoading,
      isAuthenticated: Boolean(subUser && subUser.user_type === 'platform_sub_user'),
      permissions,
      hasPermission,
      login,
      logout,
    }),
    [subUser, authLoading, permissions, hasPermission, login, logout]
  );

  return (
    <PlatformAuthContext.Provider value={value}>{children}</PlatformAuthContext.Provider>
  );
}

export function usePlatformAuth() {
  const ctx = useContext(PlatformAuthContext);
  if (!ctx) throw new Error('usePlatformAuth must be used inside PlatformAuthProvider');
  return ctx;
}
