import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  adminApi,
  getActiveOwnerPropertyId,
  hotelOwnerApi,
  invalidateApiCache,
  setActiveOwnerPropertyId,
  setUnauthorizedHandler,
} from '../services/api';

const AuthContext = createContext(null);

function isAuthorizedSuperAdmin(user) {
  return Boolean(
    user &&
      (user.role === 'SUPER_ADMIN' || user.role === 'super_admin') &&
      user.account_status === 'active'
  );
}

function isAuthorizedHotelOwner(user) {
  return Boolean(
    user &&
      (user.role === 'HOTEL_OWNER' || user.role === 'hotel_owner') &&
      user.account_status === 'active'
  );
}

function isAuthorizedHotelAdmin(user) {
  return Boolean(
    user &&
      (user.role === 'HOTEL_ADMIN_USER' || user.role === 'hotel_admin') &&
      user.account_status === 'active'
  );
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [hotelAccess, setHotelAccess] = useState(null);
  const [selectedPropertyId, setSelectedPropertyId] = useState(() => getActiveOwnerPropertyId());
  const [authLoading, setAuthLoading] = useState(true);

  const clearSession = useCallback(() => {
    setUser(null);
    setHotelAccess(null);
    setActiveOwnerPropertyId(null);
    setSelectedPropertyId(null);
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
            if (!isAuthorizedHotelOwner(currentUser)) {
              setActiveOwnerPropertyId(null);
              setSelectedPropertyId(null);
            }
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
    if (result?.account_type === 'platform_sub_user' && result?.platform_user) {
      setUser(null);
      setHotelAccess(null);
      return {
        account_type: 'platform_sub_user',
        redirect_to: result.redirect_to || '/platform/dashboard',
        platform_user: result.platform_user,
      };
    }

    const authenticatedUser = result?.user || null;

    if (!isAuthorizedSuperAdmin(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      setHotelAccess(null);
      throw new Error(
        'Access denied. Only an active Super Admin account is authorized to access this portal.'
      );
    }

    setActiveOwnerPropertyId(null);
    setSelectedPropertyId(null);
    setUser(authenticatedUser);
    setHotelAccess(result?.hotel_access || null);
    return {
      account_type: 'super_admin',
      redirect_to: result?.redirect_to || '/admin/dashboard',
      user: authenticatedUser,
    };
  }, []);

  const loginHotelOwner = useCallback(async (email, password, rememberMe = false) => {
    const result = await hotelOwnerApi.login({ email, password, rememberMe });
    if (result?.account_type === 'hotel_sub_user' && result?.hotel_staff_user) {
      setUser(null);
      setHotelAccess(null);
      return {
        account_type: 'hotel_sub_user',
        redirect_to: result.redirect_to || '/hotel/staff/dashboard',
        hotel_staff_user: result.hotel_staff_user,
      };
    }

    const authenticatedUser = result?.user || null;

    if (!isAuthorizedHotelOwner(authenticatedUser) && !isAuthorizedHotelAdmin(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setUser(null);
      setHotelAccess(null);
      throw new Error('Access denied. Only Hotel Owner, Hotel Admin, or Hotel Staff accounts can sign in here.');
    }

    if (!isAuthorizedHotelOwner(authenticatedUser)) {
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
    }
    setUser(authenticatedUser);
    setHotelAccess(null);
    return {
      account_type: isAuthorizedHotelAdmin(authenticatedUser) ? 'HOTEL_ADMIN_USER' : 'HOTEL_OWNER',
      redirect_to: result?.redirect_to || '/hotel/dashboard',
      user: authenticatedUser,
    };
  }, []);

  const enterHotelAccess = useCallback(async (propertyId) => {
    setActiveOwnerPropertyId(null);
    setSelectedPropertyId(null);
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/rates');
    const res = await adminApi.enterHotelAccess(propertyId);
    setHotelAccess(res?.hotel_access || null);
    return res;
  }, []);

  const exitHotelAccess = useCallback(async () => {
    try {
      await adminApi.exitHotelAccess();
    } finally {
      setHotelAccess(null);
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
      invalidateApiCache('/hotel-admin/');
      invalidateApiCache('/rooms/inventory');
      invalidateApiCache('/rates');
    }
  }, []);

  const selectOwnerProperty = useCallback((propertyId) => {
    setActiveOwnerPropertyId(propertyId);
    setSelectedPropertyId(propertyId ? Number(propertyId) : null);
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/rates');
  }, []);

  useEffect(() => {
    if (!isAuthorizedHotelOwner(user)) return;
    const owned = user?.owned_properties || [];
    if (owned.length === 0) {
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
      return;
    }
    const current = getActiveOwnerPropertyId();
    const matched = owned.find((p) => p.property_id === current && p.approval_status === 'approved');
    if (matched) {
      setSelectedPropertyId(matched.property_id);
      return;
    }
    const firstApproved = owned.find((p) => p.approval_status === 'approved');
    if (firstApproved) {
      setActiveOwnerPropertyId(firstApproved.property_id);
      setSelectedPropertyId(firstApproved.property_id);
    } else {
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
    }
  }, [user]);

  const refreshOwnerProperties = useCallback(async () => {
    if (!isAuthorizedHotelOwner(user)) return [];
    const res = await hotelOwnerApi.getOwnedProperties();
    const props = res?.properties || [];
    setUser((prev) => (prev ? { ...prev, owned_properties: props } : prev));
    return props;
  }, [user]);

  const logout = useCallback(async () => {
    try {
      await adminApi.logout();
    } finally {
      setUser(null);
      setHotelAccess(null);
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
    }
  }, []);

  const clearMustChangePassword = useCallback(() => {
    setUser((prev) => (prev ? { ...prev, must_change_password: false } : prev));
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
      selectedPropertyId,
      authLoading,
      isAuthenticated: isSuperAdmin,
      isHotelOwner,
      isHotelAdmin,
      isSuperAdminHotelMode,
      canAccessHotelPortal,
      login,
      loginHotelOwner,
      selectOwnerProperty,
      refreshOwnerProperties,
      enterHotelAccess,
      exitHotelAccess,
      logout,
      clearMustChangePassword,
    }),
    [
      user,
      hotelAccess,
      selectedPropertyId,
      authLoading,
      isSuperAdmin,
      isHotelOwner,
      isHotelAdmin,
      isSuperAdminHotelMode,
      canAccessHotelPortal,
      login,
      loginHotelOwner,
      selectOwnerProperty,
      refreshOwnerProperties,
      enterHotelAccess,
      exitHotelAccess,
      logout,
      clearMustChangePassword,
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
