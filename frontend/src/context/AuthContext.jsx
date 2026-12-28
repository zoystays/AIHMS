import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  adminApi,
  getActiveOwnerPropertyId,
  hotelOwnerApi,
  invalidateApiCache,
  setActiveOwnerPropertyId,
  setAdminTabScope,
  setSaHotelPropertyId,
  setUnauthorizedHandler,
} from '../services/api';

const AuthContext = createContext(null);

function isAuthorizedSuperAdmin(user) {
  return Boolean(
    user &&
      (user.role === 'SUPER_ADMIN' ||
        user.role === 'super_admin' ||
        user.role === 'ADMIN' ||
        user.role === 'admin') &&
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

const SA_HOTEL_MODE_KEY = 'aihms_sa_hotel_mode';

function setSaHotelModeFlag(active) {
  try {
    if (active) {
      window.sessionStorage?.setItem(SA_HOTEL_MODE_KEY, '1');
    } else {
      window.sessionStorage?.removeItem(SA_HOTEL_MODE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

function getSaHotelModeFlag() {
  try {
    return window.sessionStorage?.getItem(SA_HOTEL_MODE_KEY) === '1';
  } catch {
    return false;
  }
}

export function AuthProvider({ children }) {
  const [superAdminUser, setSuperAdminUser] = useState(null);
  const [hotelOwnerUser, setHotelOwnerUser] = useState(null);
  const [hotelAccess, setHotelAccess] = useState(null);
  const [saHotelMode, setSaHotelMode] = useState(() => getSaHotelModeFlag());
  const [selectedPropertyId, setSelectedPropertyId] = useState(() => getActiveOwnerPropertyId());
  const [authLoading, setAuthLoading] = useState(true);

  const updateSaHotelMode = useCallback((active) => {
    const next = Boolean(active);
    setSaHotelModeFlag(next);
    setSaHotelMode(next);
  }, []);

  const clearSuperAdminSession = useCallback(() => {
    setSuperAdminUser(null);
    setHotelAccess(null);
    setSaHotelPropertyId(null);
    updateSaHotelMode(false);
  }, [updateSaHotelMode]);

  const clearHotelOwnerSession = useCallback(() => {
    setHotelOwnerUser(null);
    setActiveOwnerPropertyId(null);
    setSelectedPropertyId(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(clearSuperAdminSession, 'super_admin');
    setUnauthorizedHandler(clearHotelOwnerSession, 'hotel_owner');
    return () => {
      setUnauthorizedHandler(null, 'super_admin');
      setUnauthorizedHandler(null, 'hotel_owner');
    };
  }, [clearSuperAdminSession, clearHotelOwnerSession]);

  useEffect(() => {
    const role = String(superAdminUser?.role || '').toUpperCase();
    if (role !== 'ADMIN') return undefined;

    const syncAdminPermissions = () => {
      if (document.visibilityState && document.visibilityState !== 'visible') return;
      adminApi
        .fetchCurrentUser()
        .then((res) => {
          if (res?.authenticated && res?.user) {
            setSuperAdminUser(res.user);
          }
        })
        .catch(() => {});
    };

    window.addEventListener('focus', syncAdminPermissions);
    document.addEventListener('visibilitychange', syncAdminPermissions);
    return () => {
      window.removeEventListener('focus', syncAdminPermissions);
      document.removeEventListener('visibilitychange', syncAdminPermissions);
    };
  }, [superAdminUser?.role]);

  useEffect(() => {
    let cancelled = false;

    const verifySessions = async () => {
      const saResult = await adminApi.fetchCurrentUser().then(
        (value) => ({ status: 'fulfilled', value }),
        (reason) => ({ status: 'rejected', reason })
      );
      const hasSaHotelMode = Boolean(
        saResult.status === 'fulfilled' && saResult.value?.hotel_access?.is_super_admin_hotel_mode
      );
      const hoResult = hasSaHotelMode
        ? { status: 'rejected', reason: null }
        : await hotelOwnerApi.fetchCurrentOwner().then(
            (value) => ({ status: 'fulfilled', value }),
            (reason) => ({ status: 'rejected', reason })
          );

      if (cancelled) return;

      let verifiedHoUser = null;
      if (hoResult.status === 'fulfilled') {
        const hoUser = hoResult.value?.user || null;
        if (isAuthorizedHotelOwner(hoUser) || isAuthorizedHotelAdmin(hoUser)) {
          verifiedHoUser = hoUser;
        }
      }
      setHotelOwnerUser(verifiedHoUser);

      if (saResult.status === 'fulfilled') {
        const saUser = saResult.value?.user || null;
        if (isAuthorizedSuperAdmin(saUser)) {
          setSuperAdminUser(saUser);
          const saHotelAccess = saResult.value?.hotel_access || null;
          setHotelAccess(saHotelAccess);
          if (!saHotelAccess?.is_super_admin_hotel_mode) {
            setSaHotelPropertyId(null);
            updateSaHotelMode(false);
          } else {
            setSaHotelPropertyId(saHotelAccess.property_id ?? null);
            if (!verifiedHoUser) {
              updateSaHotelMode(true);
            }
          }
        } else {
          setSuperAdminUser(null);
          setHotelAccess(null);
          setSaHotelPropertyId(null);
          updateSaHotelMode(false);
        }
      } else {
        setSuperAdminUser(null);
        setHotelAccess(null);
        setSaHotelPropertyId(null);
        updateSaHotelMode(false);
      }

      setAuthLoading(false);
    };

    verifySessions();
    return () => {
      cancelled = true;
    };
  }, [updateSaHotelMode]);

  const login = useCallback(async (email, password, rememberMe = false) => {
    const result = await adminApi.login({ email, password, rememberMe });
    if (result?.account_type === 'platform_sub_user' && result?.platform_user) {
      setAdminTabScope('platform');
      setSuperAdminUser({
        ...result.platform_user,
        role: 'ADMIN',
        account_status: result.platform_user.account_status || 'active',
      });
      setHotelAccess(null);
      updateSaHotelMode(false);
      return {
        account_type: 'platform_sub_user',
        redirect_to: result.redirect_to || '/admin/dashboard',
        platform_user: result.platform_user,
      };
    }

    if (result?.account_type === 'HOTEL_OWNER' && result?.user) {
      setHotelOwnerUser(result.user);
      setHotelAccess(null);
      updateSaHotelMode(false);
      return {
        account_type: 'HOTEL_OWNER',
        redirect_to: result.redirect_to || '/property/dashboard',
        user: result.user,
      };
    }

    if (result?.account_type === 'hotel_sub_user' && result?.hotel_staff_user) {
      return {
        account_type: 'hotel_sub_user',
        redirect_to: result.redirect_to || '/property/staff/dashboard',
        hotel_staff_user: result.hotel_staff_user,
      };
    }

    const authenticatedUser = result?.user || null;

    if (!isAuthorizedSuperAdmin(authenticatedUser)) {
      await adminApi.logout().catch(() => {});
      setSuperAdminUser(null);
      setHotelAccess(null);
      updateSaHotelMode(false);
      throw new Error(
        'Access denied. Only an active Super Admin account is authorized to access this portal.'
      );
    }

    setAdminTabScope('core');
    setSuperAdminUser(authenticatedUser);
    setHotelAccess(result?.hotel_access || null);
    setSaHotelPropertyId(
      result?.hotel_access?.is_super_admin_hotel_mode ? (result.hotel_access.property_id ?? null) : null
    );
    updateSaHotelMode(Boolean(result?.hotel_access?.is_super_admin_hotel_mode));
    return {
      account_type: 'super_admin',
      redirect_to: result?.redirect_to || '/admin/dashboard',
      user: authenticatedUser,
    };
  }, [updateSaHotelMode]);

  const loginHotelOwner = useCallback(async (email, password, rememberMe = false) => {
    const result = await hotelOwnerApi.login({ email, password, rememberMe });
    if (result?.account_type === 'hotel_sub_user' && result?.hotel_staff_user) {
      setHotelOwnerUser(null);
      updateSaHotelMode(false);
      return {
        account_type: 'hotel_sub_user',
        redirect_to: result.redirect_to || '/property/staff/dashboard',
        hotel_staff_user: result.hotel_staff_user,
      };
    }

    if (result?.account_type === 'HOTEL_OWNER' && result?.user) {
      setHotelOwnerUser(result.user);
      setHotelAccess(null);
      updateSaHotelMode(false);
      return {
        account_type: 'HOTEL_OWNER',
        redirect_to: result.redirect_to || '/property/dashboard',
        user: result.user,
      };
    }

    if (result?.account_type === 'hotel_sub_user' && result?.hotel_staff_user) {
      return {
        account_type: 'hotel_sub_user',
        redirect_to: result.redirect_to || '/property/staff/dashboard',
        hotel_staff_user: result.hotel_staff_user,
      };
    }

    const authenticatedUser = result?.user || null;

    if (!isAuthorizedHotelOwner(authenticatedUser) && !isAuthorizedHotelAdmin(authenticatedUser)) {
      await hotelOwnerApi.logout().catch(() => {});
      setHotelOwnerUser(null);
      throw new Error('Access denied. Only Hotel Owner, Hotel Admin, or Hotel Staff accounts can sign in here.');
    }

    if (!isAuthorizedHotelOwner(authenticatedUser)) {
      setActiveOwnerPropertyId(null);
      setSelectedPropertyId(null);
    }
    updateSaHotelMode(false);
    setHotelOwnerUser(authenticatedUser);
    return {
      account_type: isAuthorizedHotelAdmin(authenticatedUser) ? 'HOTEL_ADMIN_USER' : 'HOTEL_OWNER',
      redirect_to: result?.redirect_to || '/property/dashboard',
      user: authenticatedUser,
    };
  }, [updateSaHotelMode]);

  const enterHotelAccess = useCallback(async (propertyId) => {
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/rates');
    const res = await adminApi.enterHotelAccess(propertyId);
    const active = Boolean(res?.hotel_access?.is_super_admin_hotel_mode);
    setSaHotelPropertyId(active ? (res?.hotel_access?.property_id ?? propertyId) : null);
    updateSaHotelMode(active);
    setHotelAccess(res?.hotel_access || null);
    return res;
  }, [updateSaHotelMode]);

  const exitHotelAccess = useCallback(async () => {
    try {
      await adminApi.exitHotelAccess();
    } finally {
      setSaHotelPropertyId(null);
      updateSaHotelMode(false);
      setHotelAccess(null);
      invalidateApiCache('/hotel-admin/');
      invalidateApiCache('/rooms/inventory');
      invalidateApiCache('/rates');
    }
  }, [updateSaHotelMode]);

  const selectOwnerProperty = useCallback((propertyId) => {
    setActiveOwnerPropertyId(propertyId);
    setSelectedPropertyId(propertyId ? Number(propertyId) : null);
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/rates');
  }, []);

  useEffect(() => {
    if (!isAuthorizedHotelOwner(hotelOwnerUser)) return;
    const owned = hotelOwnerUser?.owned_properties || [];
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
  }, [hotelOwnerUser]);

  const refreshOwnerProperties = useCallback(async () => {
    if (!isAuthorizedHotelOwner(hotelOwnerUser)) return [];
    const res = await hotelOwnerApi.getOwnedProperties();
    const props = res?.properties || [];
    setHotelOwnerUser((prev) => (prev ? { ...prev, owned_properties: props } : prev));
    return props;
  }, [hotelOwnerUser]);

  const logout = useCallback(async (portalOverride) => {
    const pathname = typeof window !== 'undefined' ? window.location.pathname : '';
    const isHotelPath = pathname.startsWith('/property') || pathname.startsWith('/hotel');
    const saHotelActive = Boolean(
      isAuthorizedSuperAdmin(superAdminUser) &&
        hotelAccess?.is_super_admin_hotel_mode &&
        (saHotelMode || !hotelOwnerUser)
    );
    const targetPortal =
      portalOverride || (isHotelPath && !saHotelActive ? 'hotel_owner' : 'super_admin');

    if (targetPortal === 'hotel_owner') {
      try {
        await hotelOwnerApi.logout();
      } finally {
        clearHotelOwnerSession();
      }
      return;
    }

    try {
      await adminApi.logout();
    } finally {
      clearSuperAdminSession();
    }
  }, [superAdminUser, hotelOwnerUser, hotelAccess, saHotelMode, clearHotelOwnerSession, clearSuperAdminSession]);

  const clearMustChangePassword = useCallback(() => {
    const pathname = typeof window !== 'undefined' ? window.location.pathname : '';
    if (pathname.startsWith('/property') || pathname.startsWith('/hotel')) {
      setHotelOwnerUser((prev) => (prev ? { ...prev, must_change_password: false } : prev));
    } else {
      setSuperAdminUser((prev) => (prev ? { ...prev, must_change_password: false } : prev));
    }
  }, []);

  const isSuperAdmin = isAuthorizedSuperAdmin(superAdminUser);
  const isHotelOwner = isAuthorizedHotelOwner(hotelOwnerUser);
  const isHotelAdmin = isAuthorizedHotelAdmin(hotelOwnerUser);
  const backendHotelAccessActive = Boolean(isSuperAdmin && hotelAccess?.is_super_admin_hotel_mode);
  const isSuperAdminHotelMode = Boolean(
    backendHotelAccessActive && (saHotelMode || (!isHotelOwner && !isHotelAdmin))
  );
  const canAccessHotelPortal = Boolean(isHotelOwner || isHotelAdmin || isSuperAdminHotelMode);

  const pathname = typeof window !== 'undefined' ? window.location.pathname : '';
  const activeUser = useMemo(() => {
    if (pathname.startsWith('/property') || pathname.startsWith('/hotel')) {
      if (isSuperAdminHotelMode) {
        return superAdminUser;
      }
      return hotelOwnerUser;
    }
    return superAdminUser;
  }, [pathname, superAdminUser, hotelOwnerUser, isSuperAdminHotelMode]);

  const value = useMemo(
    () => ({
      user: activeUser,
      superAdminUser,
      hotelOwnerUser,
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
      activeUser,
      superAdminUser,
      hotelOwnerUser,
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
