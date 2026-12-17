import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { hotelStaffApi, setUnauthorizedHandler } from '../services/api';

const HotelStaffAuthContext = createContext(null);

export function HotelStaffAuthProvider({ children }) {
  const [staffUser, setStaffUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(() => setStaffUser(null), 'hotel_staff');
    return () => setUnauthorizedHandler(null, 'hotel_staff');
  }, []);

  useEffect(() => {
    let cancelled = false;
    hotelStaffApi
      .fetchMe()
      .then((res) => {
        if (!cancelled) {
          setStaffUser(res?.user || null);
        }
      })
      .catch(() => {
        if (!cancelled) setStaffUser(null);
      })
      .finally(() => {
        if (!cancelled) setAuthLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (identifier, password, rememberMe = false) => {
    const res = await hotelStaffApi.login({ identifier, password, rememberMe });
    setStaffUser(res?.user || null);
    return res?.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await hotelStaffApi.logout();
    } finally {
      setStaffUser(null);
    }
  }, []);

  const permissions = useMemo(() => staffUser?.permissions || [], [staffUser]);

  const hasPermission = useCallback(
    (code) => permissions.includes(code),
    [permissions]
  );

  const value = useMemo(
    () => ({
      staffUser,
      authLoading,
      isAuthenticated: Boolean(staffUser && staffUser.user_type === 'hotel_sub_user'),
      permissions,
      hasPermission,
      login,
      logout,
    }),
    [staffUser, authLoading, permissions, hasPermission, login, logout]
  );

  return (
    <HotelStaffAuthContext.Provider value={value}>{children}</HotelStaffAuthContext.Provider>
  );
}

export function useHotelStaffAuth() {
  const ctx = useContext(HotelStaffAuthContext);
  if (!ctx) throw new Error('useHotelStaffAuth must be used inside HotelStaffAuthProvider');
  return ctx;
}
