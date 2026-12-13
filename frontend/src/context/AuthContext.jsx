import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { adminApi, hotelOwnerApi, setUnauthorizedHandler } from '../services/api';

const AuthContext = createContext(null);

function isAuthorizedSuperAdmin(user) {
  return Boolean(user && user.role === 'super_admin' && user.account_status === 'active');
}

function isAuthorizedHotelOwner(user) {
  return Boolean(user && user.role === 'hotel_owner' && user.account_status === 'active');
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  const clearSession = useCallback(() => {
    setUser(null);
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
          if (isAuthorizedSuperAdmin(currentUser) || isAuthorizedHotelOwner(currentUser)) {
            setUser(currentUser);
          } else {
            if (currentUser) {
              await adminApi.logout().catch(() => {});
            }
            setUser(null);
          }
        }
      } catch {
        if (!cancelled) {
          setUser(null);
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

  const login = async (email, password, rememberMe = false) => {
    const result = await adminApi.login({ email, password, rememberMe });
    const authenticatedUser = result?.user || null;

    if (!isAuthorizedSuperAdmin(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      throw new Error(
        'Access denied. Only an active Super Admin account is authorized to access this portal.'
      );
    }

    setUser(authenticatedUser);
    return authenticatedUser;
  };

  const loginHotelOwner = async (email, password, rememberMe = false) => {
    const result = await hotelOwnerApi.login({ email, password, rememberMe });
    const authenticatedUser = result?.user || null;

    if (!isAuthorizedHotelOwner(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      throw new Error('Access denied. Only Hotel Owner accounts can sign in here.');
    }

    setUser(authenticatedUser);
    return authenticatedUser;
  };

  const logout = async () => {
    try {
      await adminApi.logout();
    } finally {
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        authLoading,
        isAuthenticated: isAuthorizedSuperAdmin(user),
        isHotelOwner: isAuthorizedHotelOwner(user),
        login,
        loginHotelOwner,
        logout,
      }}
    >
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
