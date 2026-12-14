const API_BASE = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL.replace(/\/+$/, '')}/api`
  : '/api';

let unauthorizedHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

const SKIP_UNAUTH_PATHS = new Set([
  '/auth/login',
  '/auth/hotel-owner/login',
  '/auth/hotel-owner/me',
  '/auth/me',
  '/auth/logout',
]);

// Short-lived in-memory GET cache & in-flight deduplication to avoid repeated remote DB round-trips on navigation
const CACHE_TTL_MS = 30000;
const getCache = new Map();
const inFlightRequests = new Map();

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

async function request(endpoint, options = {}) {
  const method = (options.method || 'GET').toUpperCase();

  if (method === 'GET') {
    const cached = getCache.get(endpoint);
    if (cached && Date.now() - cached.ts < CACHE_TTL_MS) {
      return cached.data;
    }
    const pending = inFlightRequests.get(endpoint);
    if (pending) {
      return pending;
    }
  }

  const exec = (async () => {
    const response = await fetch(`${API_BASE}${endpoint}`, {
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
      ...options,
    });

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      if (
        response.status === 401 &&
        !SKIP_UNAUTH_PATHS.has(endpoint) &&
        unauthorizedHandler
      ) {
        unauthorizedHandler();
      }
      const detail =
        typeof data?.detail === 'string'
          ? data.detail
          : Array.isArray(data?.detail)
            ? data.detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
            : `Request failed with status ${response.status}`;
      throw new Error(detail);
    }

    if (method === 'GET' && !SKIP_UNAUTH_PATHS.has(endpoint)) {
      getCache.set(endpoint, { data, ts: Date.now() });
    }
    return data;
  })();

  if (method === 'GET') {
    inFlightRequests.set(endpoint, exec);
    try {
      return await exec;
    } finally {
      inFlightRequests.delete(endpoint);
    }
  }

  return exec;
}

export const adminApi = {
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
    if (propertyId) params.set('property_id', String(propertyId));
    if (startDate) params.set('start_date', startDate);
    return request(`/rooms/inventory?${params.toString()}`);
  },

  async saveRoomsInventory({ propertyId, updates }) {
    const body = { updates };
    if (propertyId) body.property_id = Number(propertyId);
    const res = await request('/rooms/inventory', {
      method: 'PUT',
      body: JSON.stringify(body),
    });
    invalidateApiCache('/rooms/inventory');
    invalidateApiCache('/super-admin/');
    return res;
  },

  async getRatesGrid({ propertyId, startDate, days = 7 } = {}) {
    const params = new URLSearchParams({ days: String(days) });
    if (propertyId) params.set('property_id', String(propertyId));
    if (startDate) params.set('start_date', startDate);
    return request(`/rates?${params.toString()}`);
  },

  async publishRates({ propertyId, updates }) {
    const body = { updates };
    if (propertyId) body.property_id = Number(propertyId);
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

  async getDashboard() {
    return request('/hotel-admin/dashboard');
  },

  async getProperty() {
    return request('/hotel-admin/property');
  },

  async getRooms() {
    return request('/hotel-admin/rooms');
  },

  async getRates() {
    return request('/hotel-admin/rates');
  },

  async getBookings({ search = '', status = 'all' } = {}) {
    const params = new URLSearchParams({ search, status_filter: status });
    return request(`/hotel-admin/bookings?${params.toString()}`);
  },

  async updateBookingStatus(bookingId, state) {
    const res = await request(`/hotel-admin/bookings/${encodeURIComponent(bookingId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ state }),
    });
    invalidateApiCache('/hotel-admin/');
    return res;
  },

  async getGuests() {
    return request('/hotel-admin/guests');
  },

  async getReports() {
    return request('/hotel-admin/reports');
  },

  async getProfile() {
    return request('/hotel-admin/profile');
  },

  async updateProfile(payload) {
    const res = await request('/hotel-admin/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    invalidateApiCache('/hotel-admin/profile');
    return res;
  },
};
