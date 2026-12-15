const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export function fetchPublicHotels() {
  return request("/api/booking-engine/hotels");
}

export function fetchHotelDetails(propertyId) {
  return request(`/api/booking-engine/hotels/${propertyId}`);
}

export function fetchHotelBySlug(slug) {
  return request(`/api/booking-engine/hotels/by-slug/${encodeURIComponent(slug)}`);
}

export function searchAvailability({ propertyId, checkIn, checkOut, adults, children }) {
  const params = new URLSearchParams({
    property_id: String(propertyId),
    check_in: checkIn,
    check_out: checkOut,
    adults: String(adults),
    children: String(children),
  });
  return request(`/api/booking-engine/availability?${params.toString()}`);
}

export function createPublicBooking(payload) {
  return request("/api/booking-engine/bookings", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchBookingConfirmation(confirmationToken) {
  return request(`/api/booking-engine/bookings/${encodeURIComponent(confirmationToken)}`);
}
