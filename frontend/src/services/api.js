const API_BASE = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL.replace(/\/+$/, '')}/api`
  : '/api';

const unauthorizedHandlers = new Map();

export function setUnauthorizedHandler(fn, scope = 'super_admin') {
  if (typeof fn === 'function') {
    unauthorizedHandlers.set(scope, fn);
  } else {
    unauthorizedHandlers.delete(scope);
  }
}

const OWNER_PROP_STORAGE_KEY = 'aihms_owner_property_id';
const SA_HOTEL_PROP_STORAGE_KEY = 'aihms_sa_hotel_property_id';
let activeOwnerPropertyId = null;
let activeSaHotelPropertyId = null;

export function getActiveOwnerPropertyId() {
  if (activeOwnerPropertyId) return activeOwnerPropertyId;
  try {
    const raw = window.sessionStorage?.getItem(OWNER_PROP_STORAGE_KEY);
    const parsed = raw ? Number(raw) : 0;
    if (Number.isInteger(parsed) && parsed > 0) {
      activeOwnerPropertyId = parsed;
      return parsed;
    }
  } catch {
    // ignore storage access issues
  }
  return null;
}

export function setSaHotelPropertyId(propertyId) {
  const parsed = Number(propertyId);
  if (Number.isInteger(parsed) && parsed > 0) {
    activeSaHotelPropertyId = parsed;
    try {
      window.sessionStorage?.setItem(SA_HOTEL_PROP_STORAGE_KEY, String(parsed));
    } catch {
      // ignore storage access issues
    }
  } else {
    activeSaHotelPropertyId = null;
    try {
      window.sessionStorage?.removeItem(SA_HOTEL_PROP_STORAGE_KEY);
    } catch {
      // ignore storage access issues
    }
  }
}

export function getSaHotelPropertyId() {
  if (activeSaHotelPropertyId) return activeSaHotelPropertyId;
  try {
    const raw = window.sessionStorage?.getItem(SA_HOTEL_PROP_STORAGE_KEY);
    const parsed = raw ? Number(raw) : 0;
    if (Number.isInteger(parsed) && parsed > 0) {
      activeSaHotelPropertyId = parsed;
      return parsed;
    }
  } catch {
    // ignore storage access issues
  }
  return null;
}

function getEffectiveHotelPropertyId() {
  try {
    if (window.sessionStorage?.getItem('aihms_sa_hotel_mode') === '1') {
      return getSaHotelPropertyId();
    }
  } catch {
    // ignore storage access issues
  }
  return getActiveOwnerPropertyId();
}

export function setActiveOwnerPropertyId(propertyId) {
  const parsed = Number(propertyId);
  if (Number.isInteger(parsed) && parsed > 0) {
    activeOwnerPropertyId = parsed;
    try {
      window.sessionStorage?.setItem(OWNER_PROP_STORAGE_KEY, String(parsed));
    } catch {
      // ignore storage access issues
    }
  } else {
    activeOwnerPropertyId = null;
    try {
      window.sessionStorage?.removeItem(OWNER_PROP_STORAGE_KEY);
    } catch {
      // ignore storage access issues
    }
  }
}

function withOwnerProperty(path) {
  const propId = getEffectiveHotelPropertyId();
  if (!propId || path.includes('property_id=')) return path;
  const sep = path.includes('?') ? '&' : '?';
  return `${path}${sep}property_id=${encodeURIComponent(propId)}`;
}

const SKIP_UNAUTH_PATHS = new Set([
  '/auth/login',
  '/auth/refresh',
  '/auth/hotel-owner/login',
  '/auth/hotel-owner/refresh',
  '/auth/hotel-owner/me',
  '/auth/me',
  '/auth/logout',
  '/auth/hotel-owner/logout',
  '/platform-auth/login',
  '/platform-auth/refresh',
  '/platform-auth/me',
  '/platform-auth/logout',
  '/hotel-staff-auth/login',
  '/hotel-staff-auth/refresh',
  '/hotel-staff-auth/me',
  '/hotel-staff-auth/logout',
]);

const SKIP_REFRESH_PATHS = new Set([
  '/auth/login',
  '/auth/refresh',
  '/auth/logout',
  '/auth/forgot-password',
  '/auth/reset-password',
  '/auth/hotel-owner/login',
  '/auth/hotel-owner/refresh',
  '/auth/hotel-owner/logout',
  '/auth/hotel-owner/change-password',
  '/platform-auth/login',
  '/platform-auth/refresh',
  '/platform-auth/logout',
  '/hotel-staff-auth/login',
  '/hotel-staff-auth/refresh',
  '/hotel-staff-auth/logout',
]);

const REFRESH_ENDPOINTS = {
  super_admin: '/auth/refresh',
  hotel_owner: '/auth/hotel-owner/refresh',
  platform: '/platform-auth/refresh',
  hotel_staff: '/hotel-staff-auth/refresh',
};

const inFlightRefreshes = new Map();

function resolvePortalForRequest(endpoint) {
  if (endpoint.startsWith('/platform-auth') || endpoint.startsWith('/platform/')) {
    return 'platform';
  }
  if (endpoint.startsWith('/hotel-staff-auth') || endpoint.startsWith('/hotel-staff/')) {
    return 'hotel_staff';
  }
  if (endpoint.startsWith('/auth/hotel-owner') || endpoint.startsWith('/hotel-sub-users')) {
    return 'hotel_owner';
  }
  if (
    endpoint.startsWith('/auth/login') ||
    endpoint.startsWith('/auth/me') ||
    endpoint.startsWith('/auth/refresh') ||
    endpoint.startsWith('/auth/logout') ||
    endpoint.startsWith('/super-admin')
  ) {
    return 'super_admin';
  }
  try {
    const pathname = window.location?.pathname || '';
    if (pathname.startsWith('/property') || pathname.startsWith('/hotel')) {
      const saHotelMode = window.sessionStorage?.getItem('aihms_sa_hotel_mode') === '1';
      return saHotelMode ? 'super_admin' : 'hotel_owner';
    }
  } catch {
    // ignore location/storage errors
  }
  return 'super_admin';
}

async function refreshPortalSession(portal) {
  const refreshPath = REFRESH_ENDPOINTS[portal];
  if (!refreshPath) return false;
  const existing = inFlightRefreshes.get(portal);
  if (existing) return existing;

  const exec = fetch(`${API_BASE}${refreshPath}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  })
    .then((res) => res.ok)
    .catch(() => false)
    .finally(() => {
      inFlightRefreshes.delete(portal);
    });

  inFlightRefreshes.set(portal, exec);
  return exec;
}

// In-memory GET cache (fresh + stale-while-revalidate), bounded LRU, and in-flight deduplication
const CACHE_TTL_MS = 30000;
const STALE_TTL_MS = 180000;
const MAX_CACHE_ENTRIES = 120;
const DEFAULT_TIMEOUT_MS = 25000;
const getCache = new Map();
const inFlightRequests = new Map();

function setCacheEntry(key, data) {
  if (getCache.has(key)) {
    getCache.delete(key);
  } else if (getCache.size >= MAX_CACHE_ENTRIES) {
    const oldestKey = getCache.keys().next().value;
    if (oldestKey !== undefined) {
      getCache.delete(oldestKey);
    }
  }
  getCache.set(key, { data, ts: Date.now() });
}

export function invalidateApiCache(prefix = '') {
  if (!prefix) {
    getCache.clear();
    return;
  }
  for (const key of getCache.keys()) {
    if (key.startsWith(prefix)) {
      getCache.delete(key);
    }
  }
}

async function fetchJson(endpoint, options = {}) {
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timeoutId = timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null;

  const externalSignal = options.signal;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  const portal = resolvePortalForRequest(endpoint);
  const adminTabScope = portal === 'super_admin' ? getAdminTabScope() : '';
  const portalHeader =
    portal === 'super_admin' || portal === 'hotel_owner'
      ? {
          'X-AIHMS-Portal': portal,
          ...(adminTabScope ? { 'X-AIHMS-Admin-Session': adminTabScope } : {}),
        }
      : {};

  try {
    const response = await fetch(`${API_BASE}${endpoint}`, {
      credentials: 'include',
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...portalHeader,
        ...(options.headers || {}),
      },
      signal: controller.signal,
    });

    if (
      response.status === 401 &&
      !options._retried &&
      !SKIP_REFRESH_PATHS.has(endpoint) &&
      !endpoint.startsWith('/public/')
    ) {
      const refreshed = await refreshPortalSession(portal);
      if (refreshed) {
        return fetchJson(endpoint, { ...options, _retried: true });
      }
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      if (
        response.status === 401 &&
        !SKIP_UNAUTH_PATHS.has(endpoint)
      ) {
        const handler = unauthorizedHandlers.get(portal);
        if (handler) handler();
      }
      const detail =
        typeof data?.detail === 'string'
          ? data.detail
          : Array.isArray(data?.detail)
            ? data.detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
            : `Request failed with status ${response.status}`;
      throw new Error(detail);
    }

    return data;
  } finally {
    if (timeoutId !== null) clearTimeout(timeoutId);
    if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort);
  }
}

function runDeduplicatedGet(endpoint, options = {}) {
  const pending = inFlightRequests.get(endpoint);
  if (pending) {
    return pending;
  }
  const exec = fetchJson(endpoint, options)
    .then((data) => {
      if (!SKIP_UNAUTH_PATHS.has(endpoint)) {
        setCacheEntry(endpoint, data);
      }
      return data;
    })
    .finally(() => {
      inFlightRequests.delete(endpoint);
    });
  inFlightRequests.set(endpoint, exec);
  return exec;
}

export function prefetchGet(endpoint) {
  const cached = getCache.get(endpoint);
  if (cached && Date.now() - cached.ts < CACHE_TTL_MS) {
    return;
  }
  if (inFlightRequests.has(endpoint)) {
    return;
  }
  runDeduplicatedGet(endpoint).catch(() => {});
}

async function request(endpoint, options = {}) {
  const method = (options.method || 'GET').toUpperCase();

  if (method === 'GET') {
    const cached = getCache.get(endpoint);
    if (cached) {
      const age = Date.now() - cached.ts;
      if (age < CACHE_TTL_MS) {
        return cached.data;
      }
      if (age < STALE_TTL_MS && !SKIP_UNAUTH_PATHS.has(endpoint)) {
        // Stale-while-revalidate: return cached data immediately and refresh in background
        runDeduplicatedGet(endpoint, options).catch(() => {});
        return cached.data;
      }
    }
    return runDeduplicatedGet(endpoint, options);
  }

  return fetchJson(endpoint, options);
}

export const ADMIN_TAB_SCOPE_KEY = 'aihms_admin_tab_scope';

export function getAdminTabScope() {
  try {
    const val = window.sessionStorage.getItem(ADMIN_TAB_SCOPE_KEY);
    return val === 'core' || val === 'platform' ? val : '';
  } catch {
    return '';
  }
}

export function setAdminTabScope(scope) {
  try {
    if (scope === 'core' || scope === 'platform') {
      window.sessionStorage.setItem(ADMIN_TAB_SCOPE_KEY, scope);
    } else {
      window.sessionStorage.removeItem(ADMIN_TAB_SCOPE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

export const adminApi = {
  async getHotelSubscription(propertyId) {
    return request(`/super-admin/hotels/${encodeURIComponent(propertyId)}/subscription`);
  },

  async activateHotelSubscription(propertyId, payload) {
    return request(`/super-admin/hotels/${encodeURIComponent(propertyId)}/subscription/activate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async extendHotelSubscription(propertyId, payload) {
    return request(`/super-admin/hotels/${encodeURIComponent(propertyId)}/subscription/extend`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async getHotelSubscriptionAudit(propertyId) {
    return request(`/super-admin/hotels/${encodeURIComponent(propertyId)}/subscription/audit`);
  },
  async login({ email, password, rememberMe }) {
    invalidateApiCache();
    return request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        identifier: email,
        password,
        remember_me: Boolean(rememberMe),
      }),
    });
  },

  async fetchCurrentUser() {
    return request('/auth/me');
  },

  async logout() {
    invalidateApiCache();
    return request('/auth/logout', { method: 'POST' });
  },

  async getDashboard(propertyId) {
    const qs = propertyId ? `?property_id=${encodeURIComponent(propertyId)}` : '';
    return request(`/super-admin/dashboard${qs}`);
  },

  async getHotels({ search = '', status = 'all', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      status_filter: status,
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/super-admin/hotels?${params.toString()}`);
  },

  async getHotelDetails(hotelId) {
    return request(`/super-admin/hotels/${encodeURIComponent(hotelId)}`);
  },

  async updateHotelStatus(propertyId, isActive) {
    const res = await request(`/super-admin/hotels/${propertyId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: Boolean(isActive) }),
    });
    invalidateApiCache('/super-admin/hotels');
    invalidateApiCache('/super-admin/dashboard');
    return res;
  },

  async updateHotelApproval(propertyId, approvalStatus) {
    const res = await request(`/super-admin/hotels/${propertyId}/approval`, {
      method: 'PATCH',
      body: JSON.stringify({ approval_status: approvalStatus }),
    });
    invalidateApiCache('/super-admin/hotels');
    invalidateApiCache('/super-admin/dashboard');
    return res;
  },

  async getRoomTypes({ search = '', propertyId = '', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      page: String(page),
      page_size: String(pageSize),
    });
    if (propertyId) params.set('property_id', String(propertyId));
    return request(`/super-admin/rooms?${params.toString()}`);
  },

  async getRoomsInventory({ propertyId, startDate, days = 7 } = {}) {
    const params = new URLSearchParams({ days: String(days) });
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) params.set('property_id', String(resolvedPropId));
    if (startDate) params.set('start_date', startDate);
    return request(`/rooms/inventory?${params.toString()}`);
  },

  async saveRoomsInventory({ propertyId, updates }) {
    const body = { updates };
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) body.property_id = Number(resolvedPropId);
    const res = await request('/rooms/inventory', {
      method: 'PUT',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/rates');
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/super-admin/');
    return res;
  },

  async getRoomBlocks({ propertyId, statusFilter = 'active' } = {}) {
    const params = new URLSearchParams({ status_filter: statusFilter });
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) params.set('property_id', String(resolvedPropId));
    return request(`/rooms/blocks?${params.toString()}`);
  },

  async createRoomBlock({ propertyId, roomTypeId, quantity, startDate, endDate, reason, notes = '' }) {
    const body = {
      room_type_id: roomTypeId,
      quantity: Number(quantity),
      start_date: startDate,
      end_date: endDate,
      reason,
      notes,
    };
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) body.property_id = Number(resolvedPropId);
    const res = await request('/rooms/blocks', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/rooms/');
    invalidateApiCache('/rates');
    invalidateApiCache('/hotel-admin/');
    return res;
  },

  async releaseRoomBlock({ propertyId, blockId }) {
    const params = new URLSearchParams();
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) params.set('property_id', String(resolvedPropId));
    const qs = params.toString() ? `?${params.toString()}` : '';
    const res = await request(`/rooms/blocks/${encodeURIComponent(blockId)}/release${qs}`, {
      method: 'POST',
    });
    invalidateApiCache('/rooms/');
    invalidateApiCache('/rates');
    invalidateApiCache('/hotel-admin/');
    return res;
  },

  async unblockRooms({ propertyId, roomTypeId, quantity, startDate, endDate }) {
    const body = {
      room_type_id: roomTypeId,
      quantity: Number(quantity),
      start_date: startDate,
      end_date: endDate || startDate,
    };
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) body.property_id = Number(resolvedPropId);
    const res = await request('/rooms/blocks/unblock', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/rooms/');
    invalidateApiCache('/rates');
    invalidateApiCache('/hotel-admin/');
    return res;
  },

  async getRatesGrid({ propertyId, startDate, days = 7 } = {}) {
    const params = new URLSearchParams({ days: String(days) });
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) params.set('property_id', String(resolvedPropId));
    if (startDate) params.set('start_date', startDate);
    return request(`/rates?${params.toString()}`);
  },

  async publishRates({ propertyId, updates }) {
    const body = { updates };
    const resolvedPropId = propertyId || getEffectiveHotelPropertyId();
    if (resolvedPropId) body.property_id = Number(resolvedPropId);
    const res = await request('/rates/publish', {
      method: 'PUT',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/rates');
    invalidateApiCache('/super-admin/');
    return res;
  },

  async getBookings({ search = '', propertyId = '', status = 'all', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      status_filter: status,
      page: String(page),
      page_size: String(pageSize),
    });
    if (propertyId) params.set('property_id', String(propertyId));
    return request(`/super-admin/bookings?${params.toString()}`);
  },

  async updateBookingStatus(bookingId, state) {
    const res = await request(`/super-admin/bookings/${encodeURIComponent(bookingId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ state }),
    });
    invalidateApiCache('/super-admin/bookings');
    invalidateApiCache('/super-admin/dashboard');
    return res;
  },

  async getUsers() {
    const res = await request('/auth/users');
    return res?.users || [];
  },

  async updateUser(userId, payload) {
    const res = await request(`/auth/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/auth/users');
    invalidateApiCache('/super-admin/dashboard');
    return res;
  },

  async getLogs({ search = '', propertyId = '', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      page: String(page),
      page_size: String(pageSize),
    });
    if (propertyId) params.set('property_id', String(propertyId));
    return request(`/super-admin/logs?${params.toString()}`);
  },

  async getSettings() {
    return request('/settings');
  },

  async saveHotelSettings(payload) {
    const res = await request('/settings/hotel', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/settings');
    invalidateApiCache('/super-admin/hotels');
    return res;
  },

  async saveBookingsSettings(showOtaBreakup) {
    const res = await request('/settings/bookings', {
      method: 'PUT',
      body: JSON.stringify({ show_ota_breakup: Boolean(showOtaBreakup) }),
    });
    invalidateApiCache('/settings');
    return res;
  },

  async saveRateplanConfig(delinkBaseRate) {
    const res = await request('/settings/rateplan-config', {
      method: 'PUT',
      body: JSON.stringify({ delink_base_rate: Boolean(delinkBaseRate) }),
    });
    invalidateApiCache('/settings');
    return res;
  },

  async enterHotelAccess(propertyId) {
    const res = await request(`/super-admin/hotels/${encodeURIComponent(propertyId)}/access`, {
      method: 'POST',
    });
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/');
    invalidateApiCache('/rates');
    return res;
  },

  async exitHotelAccess() {
    const res = await request('/super-admin/hotel-access/exit', {
      method: 'POST',
    });
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/rooms/');
    invalidateApiCache('/rates');
    return res;
  },

  async getHotelAccessLogs({ page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/super-admin/hotel-access-logs?${params.toString()}`);
  },
};

export const publicOnboardingApi = {
  async submit(payload) {
    return request('/public/onboarding', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async previewSlug(hotelName) {
    return request(`/public/onboarding/slug-preview?hotel_name=${encodeURIComponent(hotelName)}`);
  },

  async getHotelBySlug(slug) {
    return request(`/public/onboarding/hotel/${encodeURIComponent(slug)}`);
  },
};

export const hotelOwnerApi = {
  async login({ email, password, rememberMe }) {
    invalidateApiCache();
    return request('/auth/hotel-owner/login', {
      method: 'POST',
      body: JSON.stringify({
        identifier: email,
        password,
        remember_me: Boolean(rememberMe),
      }),
    });
  },

  async fetchCurrentOwner() {
    return request('/auth/hotel-owner/me');
  },

  async logout() {
    invalidateApiCache('/hotel-admin/');
    invalidateApiCache('/auth/hotel-owner/');
    invalidateApiCache('/hotel-sub-users/');
    return request('/auth/hotel-owner/logout', { method: 'POST' });
  },

  async resetPasswordWithOld({ identifier, currentPassword, newPassword, confirmNewPassword }) {
    return request('/auth/hotel-owner/change-password', {
      method: 'POST',
      body: JSON.stringify({
        identifier,
        current_password: currentPassword,
        new_password: newPassword,
        confirm_new_password: confirmNewPassword,
      }),
    });
  },

  async getOwnedProperties() {
    return request('/hotel-admin/owned-properties');
  },

  async authorizeAddHotelEntry() {
    return request('/hotel-admin/properties/onboard-entry', {
      method: 'POST',
    });
  },

  async getAddHotelEntryStatus() {
    return request('/hotel-admin/properties/onboard-entry/status', {
      noCache: true,
    });
  },

  async clearAddHotelEntry() {
    return request('/hotel-admin/properties/onboard-entry', {
      method: 'DELETE',
    });
  },

  async onboardAdditionalProperty(payload) {
    const res = await request('/hotel-admin/properties/onboard', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/owned-properties');
    return res;
  },

  async getDashboard() {
    return request(withOwnerProperty('/hotel-admin/dashboard'));
  },

  async getProperty() {
    return request(withOwnerProperty('/hotel-admin/property'));
  },

  async getRooms() {
    return request(withOwnerProperty('/hotel-admin/rooms'));
  },

  async getRates() {
    return request(withOwnerProperty('/hotel-admin/rates'));
  },

  async updateBaseRates(updates) {
    const res = await request(withOwnerProperty('/hotel-admin/rates/base'), {
      method: 'PUT',
      body: JSON.stringify({ updates }),
    });
    invalidateApiCache('/hotel-admin/rates');
    invalidateApiCache('/rates');
    return res;
  },

  async getBookings({ search = '', status = 'all' } = {}) {
    const params = new URLSearchParams({ search, status_filter: status });
    return request(withOwnerProperty(`/hotel-admin/bookings?${params.toString()}`));
  },

  async getBookingEngineBookings({ search = '', status = 'all' } = {}) {
    const params = new URLSearchParams({ search, status_filter: status });
    return request(withOwnerProperty(`/hotel-admin/booking-engine/bookings?${params.toString()}`));
  },

  async getRoomChart({ startDate, days = 15 } = {}) {
    const params = new URLSearchParams({ days: String(days) });
    if (startDate) params.set('start_date', startDate);
    return request(withOwnerProperty(`/hotel-admin/room-chart?${params.toString()}`), {
      cache: 'no-store',
    });
  },

  async getRoomBlocks() {
    return request(withOwnerProperty('/rooms/blocks'));
  },

  async createRoomBlock(payload) {
    return request(withOwnerProperty('/rooms/blocks'), {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async deleteRoomBlock(blockId) {
    return request(withOwnerProperty(`/rooms/blocks/${encodeURIComponent(blockId)}`), {
      method: 'DELETE',
    });
  },

  async getBookingConfirmation(bookingId) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/confirmation`));
  },

  async getBookingRemarks(bookingId) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/remarks`));
  },

  async addBookingRemark(bookingId, payload) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/remarks`), {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async deleteBookingRemark(bookingId, remarkId) {
    return request(
      withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/remarks/${encodeURIComponent(remarkId)}`),
      { method: 'DELETE' }
    );
  },

  async updateBookingThrough(bookingId, bookingThrough) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/booking-through`), {
      method: 'PATCH',
      body: JSON.stringify({ booking_through: bookingThrough }),
    });
  },

  async getBookingGuests(bookingId) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests`));
  },

  async addBookingGuest(bookingId, payload) {
    return request(withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests`), {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async updateBookingGuest(bookingId, guestId, payload) {
    return request(
      withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}`),
      { method: 'PUT', body: JSON.stringify(payload) }
    );
  },

  async deleteBookingGuest(bookingId, guestId) {
    return request(
      withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}`),
      { method: 'DELETE' }
    );
  },

  async uploadGuestPhoto(bookingId, guestId, file, consent) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('consent', consent ? 'true' : 'false');
    const res = await fetch(`/api${withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/photo`)}`, {
      method: 'POST',
      body: fd,
      credentials: 'include',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || 'Failed to upload guest photo.');
    }
    return res.json();
  },

  async deleteGuestPhoto(bookingId, guestId) {
    return request(
      withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/photo`),
      { method: 'DELETE' }
    );
  },

  async uploadGuestDocument(bookingId, guestId, file, docType, consent, docNumberMasked = '') {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_type', docType);
    fd.append('consent', consent ? 'true' : 'false');
    if (docNumberMasked) fd.append('doc_number_masked', docNumberMasked);
    const res = await fetch(`/api${withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/documents`)}`, {
      method: 'POST',
      body: fd,
      credentials: 'include',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.detail || 'Failed to upload identity document.');
    }
    return res.json();
  },

  async deleteGuestDocument(bookingId, guestId, docId) {
    return request(
      withOwnerProperty(
        `/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/documents/${encodeURIComponent(docId)}`
      ),
      { method: 'DELETE' }
    );
  },

  guestPhotoUrl(bookingId, guestId) {
    return `/api${withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/photo`)}`;
  },

  guestDocumentUrl(bookingId, guestId, docId) {
    return `/api${withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/guests/${encodeURIComponent(guestId)}/documents/${encodeURIComponent(docId)}`)}`;
  },

  async getMasterRatePlans() {
    return request('/super-admin/master/rate-plans');
  },

  async createLiveBooking(payload) {
    const propertyId = getActiveOwnerPropertyId();
    const body = {
      ...payload,
      ...(propertyId && !payload?.property_id ? { property_id: Number(propertyId) } : {}),
    };
    const res = await request('/bookings/live', {
      method: 'POST',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/hotel-admin/bookings');
    invalidateApiCache('/hotel-admin/rates');
    invalidateApiCache('/rates');
    return res;
  },

  async getBookingEngineSettings() {
    return request(withOwnerProperty('/hotel-admin/booking-engine/settings'));
  },

  async updateBookingEngineSettings(payload) {
    const res = await request(withOwnerProperty('/hotel-admin/booking-engine/settings'), {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/booking-engine/settings');
    return res;
  },

  async uploadBookingEngineMedia(file) {
    const dataBase64 = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('Failed to read image file.'));
      reader.readAsDataURL(file);
    });
    return request(withOwnerProperty('/hotel-admin/booking-engine/media'), {
      method: 'POST',
      body: JSON.stringify({
        filename: file.name || 'image.png',
        content_type: file.type || 'image/png',
        data_base64: dataBase64,
      }),
    });
  },

  async deleteBookingEngineMedia(filename) {
    return request(
      withOwnerProperty(`/hotel-admin/booking-engine/media/${encodeURIComponent(filename)}`),
      { method: 'DELETE' }
    );
  },

  async confirmBookingEngineBooking(bookingId) {
    const res = await request(
      withOwnerProperty(`/hotel-admin/booking-engine/bookings/${encodeURIComponent(bookingId)}/confirm`),
      { method: 'POST' }
    );
    invalidateApiCache('/hotel-admin/booking-engine/bookings');
    invalidateApiCache('/hotel-admin/bookings');
    invalidateApiCache('/hotel-admin/dashboard');
    invalidateApiCache('/rooms/inventory');
    return res;
  },

  async cancelBookingEngineBooking(bookingId) {
    const res = await request(
      withOwnerProperty(`/hotel-admin/booking-engine/bookings/${encodeURIComponent(bookingId)}/cancel`),
      { method: 'POST' }
    );
    invalidateApiCache('/hotel-admin/booking-engine/bookings');
    invalidateApiCache('/hotel-admin/bookings');
    invalidateApiCache('/hotel-admin/dashboard');
    invalidateApiCache('/rooms/inventory');
    return res;
  },

  async updateBookingStatus(bookingId, state) {
    const res = await request(
      withOwnerProperty(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/status`),
      {
        method: 'PATCH',
        body: JSON.stringify({ state }),
      }
    );
    invalidateApiCache('/hotel-admin/');
    return res;
  },

  async getGuests() {
    return request(withOwnerProperty('/hotel-admin/guests'));
  },

  async getReports() {
    return request(withOwnerProperty('/hotel-admin/reports'));
  },

  async getProfile() {
    return request(withOwnerProperty('/hotel-admin/profile'));
  },

  async updateProfile(payload) {
    const res = await request(withOwnerProperty('/hotel-admin/profile'), {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/profile');
    return res;
  },

  async getOtaCredentials() {
    return request(withOwnerProperty('/hotel-admin/ota/credentials'));
  },

  async createOtaCredential(payload) {
    const res = await request(withOwnerProperty('/hotel-admin/ota/credentials'), {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/ota/');
    return res;
  },

  async updateOtaCredential(credentialId, payload) {
    const res = await request(withOwnerProperty(`/hotel-admin/ota/credentials/${credentialId}`), {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/ota/');
    return res;
  },

  async getOtaRoomMappings() {
    return request(withOwnerProperty('/hotel-admin/ota/room-mappings'));
  },

  async saveOtaRoomMappings(mappings) {
    const res = await request(withOwnerProperty('/hotel-admin/ota/room-mappings'), {
      method: 'PUT',
      body: JSON.stringify({ mappings }),
    });
    invalidateApiCache('/hotel-admin/ota/');
    return res;
  },

  async getOtaRatePlanMappings() {
    return request(withOwnerProperty('/hotel-admin/ota/rate-plan-mappings'));
  },

  async saveOtaRatePlanMappings(mappings) {
    const res = await request(withOwnerProperty('/hotel-admin/ota/rate-plan-mappings'), {
      method: 'PUT',
      body: JSON.stringify({ mappings }),
    });
    invalidateApiCache('/hotel-admin/ota/');
    return res;
  },

  async getStaffPermissions() {
    return request('/hotel-owner/permissions');
  },

  async getStaffRoles() {
    return request('/hotel-owner/roles');
  },

  async createStaffRole(payload) {
    const res = await request('/hotel-owner/roles', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-owner/');
    return res;
  },

  async updateStaffRole(roleId, payload) {
    const res = await request(`/hotel-owner/roles/${encodeURIComponent(roleId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-owner/');
    return res;
  },

  async deleteStaffRole(roleId) {
    const res = await request(`/hotel-owner/roles/${encodeURIComponent(roleId)}`, {
      method: 'DELETE',
    });
    invalidateApiCache('/hotel-owner/');
    return res;
  },

  async getStaffMembers() {
    return request('/hotel-owner/staff');
  },

  async createStaffMember(payload) {
    const res = await request('/hotel-owner/staff', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-owner/');
    return res;
  },

  async updateStaffMember(staffId, payload) {
    const res = await request(`/hotel-owner/staff/${encodeURIComponent(staffId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-owner/');
    return res;
  },

  async getStaffAuditLogs() {
    return request('/hotel-owner/staff-audit-logs');
  },
};

export const platformManagementApi = {
  async getPermissions() {
    return request('/super-admin/platform-permissions');
  },

  async getRoles() {
    return request('/super-admin/platform-roles');
  },

  async createRole(payload) {
    const res = await request('/super-admin/platform-roles', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/super-admin/platform-');
    return res;
  },

  async updateRole(roleId, payload) {
    const res = await request(`/super-admin/platform-roles/${encodeURIComponent(roleId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/super-admin/platform-');
    return res;
  },

  async deleteRole(roleId) {
    const res = await request(`/super-admin/platform-roles/${encodeURIComponent(roleId)}`, {
      method: 'DELETE',
    });
    invalidateApiCache('/super-admin/platform-');
    return res;
  },

  async getSubUsers() {
    return request('/super-admin/sub-users');
  },

  async createSubUser(payload) {
    const res = await request('/super-admin/sub-users', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/super-admin/sub-users');
    return res;
  },

  async updateSubUser(subUserId, payload) {
    const res = await request(`/super-admin/sub-users/${encodeURIComponent(subUserId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/super-admin/sub-users');
    return res;
  },

  async getAuditLogs() {
    return request('/super-admin/sub-user-audit-logs');
  },
};

export const platformApi = {
  async login({ identifier, password, rememberMe }) {
    invalidateApiCache();
    return request('/platform-auth/login', {
      method: 'POST',
      body: JSON.stringify({
        identifier,
        password,
        remember_me: Boolean(rememberMe),
      }),
    });
  },

  async fetchMe() {
    return request('/platform-auth/me');
  },

  async logout() {
    invalidateApiCache();
    return request('/platform-auth/logout', { method: 'POST' });
  },

  async getDashboard() {
    return request('/platform/dashboard');
  },

  async getHotels({ search = '', status = 'all', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      status_filter: status,
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/platform/hotels?${params.toString()}`);
  },

  async getRooms({ search = '', page = 1, pageSize = 25 } = {}) {
    const params = new URLSearchParams({
      search,
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/platform/rooms?${params.toString()}`);
  },

  async getBookings({ search = '', status = 'all', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      status_filter: status,
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/platform/bookings?${params.toString()}`);
  },

  async getLogs({ search = '', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      search,
      page: String(page),
      page_size: String(pageSize),
    });
    return request(`/platform/logs?${params.toString()}`);
  },
};

export const hotelStaffApi = {
  async login({ identifier, password, rememberMe }) {
    invalidateApiCache();
    return request('/hotel-staff-auth/login', {
      method: 'POST',
      body: JSON.stringify({
        identifier,
        password,
        remember_me: Boolean(rememberMe),
      }),
    });
  },

  async fetchMe() {
    return request('/hotel-staff-auth/me');
  },

  async logout() {
    invalidateApiCache();
    return request('/hotel-staff-auth/logout', { method: 'POST' });
  },

  async getDashboard() {
    return request('/hotel-staff/dashboard');
  },

  async getRoomsInventory(startDate, days = 7) {
    const params = new URLSearchParams({ days: String(days) });
    if (startDate) params.set('start_date', startDate);
    return request(`/hotel-staff/rooms/inventory?${params.toString()}`);
  },

  async saveRoomsInventory(payload) {
    const res = await request('/hotel-staff/rooms/inventory', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-staff/');
    return res;
  },

  async getRates(startDate, days = 7) {
    const params = new URLSearchParams({ days: String(days) });
    if (startDate) params.set('start_date', startDate);
    return request(`/hotel-staff/rates?${params.toString()}`);
  },

  async publishRates(payload) {
    const res = await request('/hotel-staff/rates/publish', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-staff/');
    return res;
  },

  async getBookings({ status = 'all' } = {}) {
    const params = new URLSearchParams({ status_filter: status });
    return request(`/hotel-staff/bookings?${params.toString()}`);
  },

  async updateBookingStatus(bookingId, state) {
    const res = await request(`/hotel-staff/bookings/${encodeURIComponent(bookingId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ state }),
    });
    invalidateApiCache('/hotel-staff/');
    return res;
  },

  async getGuests() {
    return request('/hotel-staff/guests');
  },

  async getReports() {
    return request('/hotel-staff/reports');
  },
};
