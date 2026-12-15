import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { adminApi, hotelOwnerApi, setUnauthorizedHandler } from '../services/api';

const AuthContext = createContext(null);

function isAuthorizedSuperAdmin(user) {
  return Boolean(user && user.role === 'super_admin' && user.account_status === 'active');
}

function isAuthorizedHotelOwner(user) {
  return Boolean(user && user.role === 'hotel_owner' && user.account_status === 'active');
}

function isAuthorizedHotelAdmin(user) {
  return Boolean(user && user.role === 'hotel_admin' && user.account_status === 'active');
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [hotelAccess, setHotelAccess] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  const clearSession = useCallback(() => {
    setUser(null);
    setHotelAccess(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(clearSession);
    return () => setUnauthorizedHandler(null);
  }, [clearSession]);

  useEffect(() => {
    let cancelled = false;

    const verifySession = async () => {
      try {
        const res = await adminApi.fetchCurrentUser();
        const currentUser = res?.user || null;
        if (!cancelled) {
          if (
            isAuthorizedSuperAdmin(currentUser) ||
            isAuthorizedHotelOwner(currentUser) ||
            isAuthorizedHotelAdmin(currentUser)
          ) {
            setUser(currentUser);
            setHotelAccess(res?.hotel_access || null);
          } else {
            if (currentUser) {
              await adminApi.logout().catch(() => {});
            }
            setUser(null);
            setHotelAccess(null);
          }
        }
      } catch {
        if (!cancelled) {
          setUser(null);
          setHotelAccess(null);
        }
      } finally {
        if (!cancelled) {
          setAuthLoading(false);
        }
      }
    };

    verifySession();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email, password, rememberMe = false) => {
    const result = await adminApi.login({ email, password, rememberMe });
    const authenticatedUser = result?.user || null;

    if (!isAuthorizedSuperAdmin(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      setHotelAccess(null);
      throw new Error(
        'Access denied. Only an active Super Admin account is authorized to access this portal.'
      );
    }

    setUser(authenticatedUser);
    setHotelAccess(result?.hotel_access || null);
    return authenticatedUser;
  }, []);

  const loginHotelOwner = useCallback(async (email, password, rememberMe = false) => {
    const result = await hotelOwnerApi.login({ email, password, rememberMe });
    const authenticatedUser = result?.user || null;

    if (!isAuthorizedHotelOwner(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      setHotelAccess(null);
      throw new Error('Access denied. Only Hotel Owner accounts can sign in here.');
    }

    setUser(authenticatedUser);
    setHotelAccess(null);
    return authenticatedUser;
  }, []);

  const enterHotelAccess = useCallback(async (propertyId) => {
    const res = await adminApi.enterHotelAccess(propertyId);
    setHotelAccess(res?.hotel_access || null);
    return res;
  }, []);

  const exitHotelAccess = useCallback(async () => {
    try {
      await adminApi.exitHotelAccess();
    } finally {
      setHotelAccess(null);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await adminApi.logout();
    } finally {
      setUser(null);
      setHotelAccess(null);
    }
  }, []);

  const isSuperAdmin = isAuthorizedSuperAdmin(user);
  const isHotelOwner = isAuthorizedHotelOwner(user);
  const isHotelAdmin = isAuthorizedHotelAdmin(user);
  const isSuperAdminHotelMode = Boolean(isSuperAdmin && hotelAccess?.is_super_admin_hotel_mode);
  const canAccessHotelPortal = Boolean(isHotelOwner || isHotelAdmin || isSuperAdminHotelMode);

  const value = useMemo(
    () => ({
      user,
      hotelAccess,
      authLoading,
      isAuthenticated: isSuperAdmin,
      isHotelOwner,
      isHotelAdmin,
      isSuperAdminHotelMode,
      canAccessHotelPortal,
      login,
      loginHotelOwner,
      enterHotelAccess,
      exitHotelAccess,
      logout,
    }),
    [
      user,
      hotelAccess,
      authLoading,
      isSuperAdmin,
      isHotelOwner,
      isHotelAdmin,
      isSuperAdminHotelMode,
      canAccessHotelPortal,
      login,
      loginHotelOwner,
      enterHotelAccess,
      exitHotelAccess,
      logout,
    ]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
