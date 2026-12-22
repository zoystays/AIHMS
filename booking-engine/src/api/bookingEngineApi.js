const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "";

export function resolveMediaUrl(url) {
  if (typeof url !== "string") return "";
  const trimmed = url.trim();
  if (!trimmed) return "";
  if (
    trimmed.startsWith("http://") ||
    trimmed.startsWith("https://") ||
    trimmed.startsWith("data:") ||
    trimmed.startsWith("blob:") ||
    trimmed.startsWith("//")
  ) {
    return trimmed;
  }
  if (trimmed.startsWith("/")) {
    return `${API_BASE_URL}${trimmed}`;
  }
  return trimmed;
}

function extractErrorMessage(errBody, status) {
  const detail = errBody?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          return item.msg || item.message || JSON.stringify(item);
        }
        return String(item);
      })
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join("; ");
    }
  }
  if (detail && typeof detail === "object") {
    return detail.message || detail.msg || JSON.stringify(detail);
  }
  if (typeof errBody?.message === "string" && errBody.message.trim()) {
    return errBody.message;
  }
  return `Request failed (${status})`;
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(errBody, res.status));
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

export function searchAvailability({ propertyId, checkIn, checkOut, adults, children, numRooms = 1 }) {
  const params = new URLSearchParams({
    property_id: String(propertyId),
    check_in: checkIn,
    check_out: checkOut,
    adults: String(adults),
    children: String(children),
    num_rooms: String(numRooms),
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
