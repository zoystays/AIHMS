# AIHMS Performance Optimization Report

**Date:** 2026-12-15  
**Scope:** Full-stack performance audit, safe frontend/backend/schema optimizations, and verification across React + Vite (`frontend/`), FastAPI + SQLAlchemy (`backend/`), and MySQL schema definitions (`backend/schema.sql`, `backend/app/models.py`).  
**Constraints Preserved:** No production database records or schema were modified, no deployments were triggered, and all Super Admin, Hotel Admin, Hotel Access Mode, property isolation, onboarding, bookings, and Aiosell workflows remain intact.

---

## 1. Initial Performance Problems Discovered

1. **Large Monolithic Entry Bundle & Unsplit Vendor/Layout Code:** `frontend/vite.config.js` had no `manualChunks` configuration, and `AdminLayout`, `HotelLayout`, `LoginPage`, and `HotelLoginPage` were statically imported in `App.jsx`, producing a `313.12 kB` (`95.41 kB` gzip) `index` bundle.
2. **Render-Blocking Font Stylesheet:** `frontend/index.html` loaded Google Fonts synchronously in `<head>`, blocking first paint on external CSS.
3. **Full-Screen Navigation Loaders & Plain Text Loading States:** Route transitions hid content behind plain `"Loading page..."` / `"Loading..."` text instead of keeping the layout shell mounted with skeleton loaders.
4. **No Stale-While-Revalidate (SWR), No Request Timeouts, Unbounded Cache, and No Prefetching:** `frontend/src/services/api.js` discarded cached entries after 30s, had no `AbortController` timeout, no LRU cap, and no route/data prefetching on navigation hover.
5. **Unnecessary Re-renders & Un-debounced/Sequential Operations:**
   - `AuthContext.jsx` recreated its provider `value` object and handler closures on every render.
   - `AdminLayout.jsx`, `Sidebar.jsx`, and `Header.jsx` were not memoized.
   - `RoomsPage.jsx` fired an API call on every keystroke without `useDebouncedValue`.
   - `UsersPage.jsx` and `HotelDetailsPage.jsx` recomputed derived lists/totals on every render.
   - `SettingsPage.jsx` executed 3 independent save requests sequentially.
   - `HotelsPage.jsx` and `BookingsPage.jsx` did not reset `page` to `1` on filter changes and lacked pagination controls beyond row 20.
6. **Two Auth DB Queries Per Request:** `backend/app/security.py:decode_and_validate_session` queried `auth_sessions` and `users` separately on every authenticated request.
7. **Repeated Row-Locking `expire_tentative_bookings` Calls:** `bookings.py:expire_tentative_bookings` ran `SELECT ... FOR UPDATE` on every read/write request (and twice back-to-back in `GET /api/bookings/live`), acquiring InnoDB locks even when 0 overdue tentative bookings existed.
8. **Full-Table Python Aggregation in Dashboards:** `super_admin.py:get_dashboard` and `hotel_admin.py:owner_dashboard` loaded all `Booking` and `reservations` rows into Python memory just to compute `COUNT` and `SUM(amount_after_tax)`.
9. **N+1 Queries & Non-Sargable Predicates:**
   - `settings.py:save_rateplans` queried `RatePlanConfig` inside a loop.
   - `hotels.py:update_hotel` queried `COUNT(Booking.id)` inside a loop per removed room type.
   - `webhooks.py` lazy-loaded `Booking.room_type`.
   - `bookings.py` used `func.date(Booking.booked_on)` which prevents index usage on `booked_on`.
10. **Missing Response Compression & Suboptimal Pool Settings:** `main.py` lacked `GZipMiddleware`, and `database.py` relied on default `pool_size=5` with `pool_recycle=3600` (longer than typical managed MySQL idle timeouts).
11. **Missing Composite Indexes in ORM Models:** `bookings`, `rate_publish_logs`, and `auth_sessions` lacked composite indexes matching hot filter/expiry/sort predicates.

---

## 2. Root Cause of Each Problem

- **Frontend Bundle & Navigation:** Lack of `manualChunks` in Vite, static layout/login imports in `App.jsx`, and top-level-only `<Suspense>` caused larger initial JS downloads and shell unmounting during chunk loads.
- **API Latency & Lock Contention:** Separate `AuthSession`/`User` lookups, unconditional `with_for_update()` scans in `expire_tentative_bookings`, and ORM full-table loads (`_collect_all_bookings`, `_collect_property_bookings`) multiplied SQL round-trips and CPU/memory work per request.
- **Uncompressed Payloads:** Large JSON responses (grids, bookings, dashboards) were sent uncompressed over the network.

---

## 3. Files Modified & Created

### Frontend
- `frontend/index.html` (modified)
- `frontend/vite.config.js` (modified)
- `frontend/src/components/common/Skeleton.jsx` (**created**)
- `frontend/src/services/api.js` (modified)
- `frontend/src/context/AuthContext.jsx` (modified)
- `frontend/src/App.jsx` (modified)
- `frontend/src/components/layout/AdminLayout.jsx` (modified)
- `frontend/src/components/layout/Sidebar.jsx` (modified)
- `frontend/src/components/layout/Header.jsx` (modified)
- `frontend/src/components/hotel/HotelLayout.jsx` (modified)
- `frontend/src/pages/DashboardPage.jsx` (modified)
- `frontend/src/pages/HotelsPage.jsx` (modified)
- `frontend/src/pages/BookingsPage.jsx` (modified)
- `frontend/src/pages/RoomsPage.jsx` (modified)
- `frontend/src/pages/UsersPage.jsx` (modified)
- `frontend/src/pages/SettingsPage.jsx` (modified)
- `frontend/src/pages/HotelDetailsPage.jsx` (modified)
- `frontend/src/pages/UpdateRoomsPage.jsx` (modified)
- `frontend/src/pages/UpdateRatesPage.jsx` (modified)
- `frontend/src/pages/hotel/HotelPortalPages.jsx` (modified)

### Backend
- `backend/app/database.py` (modified)
- `backend/app/main.py` (modified)
- `backend/app/security.py` (modified)
- `backend/app/models.py` (modified)
- `backend/app/routers/bookings.py` (modified)
- `backend/app/routers/super_admin.py` (modified)
- `backend/app/routers/hotel_admin.py` (modified)
- `backend/app/routers/hotels.py` (modified)
- `backend/app/routers/settings.py` (modified)
- `backend/app/routers/webhooks.py` (modified)

---

## 4. Exact Changes Made

### 5. Frontend Optimizations Implemented
- **Non-blocking Font CSS (`frontend/index.html`):** Switched Google Fonts `<link>` to `media="print" onload="this.media='all'"` with `<noscript>` fallback.
- **Vendor Chunk Splitting (`frontend/vite.config.js`):** Configured `manualChunks(id)` to split `vendor-react` (`react`, `react-dom`, `react-router-dom`) and `vendor-icons` (`lucide-react`).
- **Route Code Splitting & Persistent Layout Shells (`App.jsx`, `AdminLayout.jsx`, `HotelLayout.jsx`):** Lazily loaded `AdminLayout`, `HotelLayout`, `LoginPage`, and `HotelLoginPage`, and placed `<Suspense fallback={<PageContentSkeleton />}>` around `<Outlet />` inside both layouts.
- **SWR Caching, Bounded LRU, Timeouts & Prefetching (`services/api.js`):** Added `STALE_TTL_MS = 180000`, `MAX_CACHE_ENTRIES = 120`, `DEFAULT_TIMEOUT_MS = 25000` via `AbortController`, and `prefetchGet(endpoint)` triggered on sidebar link hover/focus (`Sidebar.jsx`, `HotelLayout.jsx`).
- **Skeleton Loaders (`Skeleton.jsx` + all data pages):** Replaced plain `"Loading..."` strings with `PageContentSkeleton`, `DashboardSkeleton`, `TableSkeleton`, and `CardsSkeleton`.
- **Memoization, Debouncing, Pagination & Parallel Saves:**
  - `AuthContext.jsx`: Wrapped auth actions in `useCallback` and provider `value` in `useMemo`.
  - `Sidebar.jsx`, `Header.jsx`: Wrapped in `React.memo`.
  - `RoomsPage.jsx`: Added `useDebouncedValue(searchQuery, 250)`.
  - `UsersPage.jsx`: Added `useDebouncedValue(searchQuery, 200)` and `useMemo` for filtered rows.
  - `HotelDetailsPage.jsx`: Memoized `totalRooms` and `totalAvailable`.
  - `SettingsPage.jsx`: Parallelized `saveHotelSettings`, `saveBookingsSettings`, and `saveRateplanConfig` via `Promise.all`.
  - `HotelsPage.jsx` & `BookingsPage.jsx`: Reset `page` to `1` on filter changes and added `Prev`/`Next` pagination controls when `total > 20`.

### 6. Backend Optimizations Implemented
- **Connection Pool Tuning (`backend/app/database.py`):** Configured `pool_size=10`, `max_overflow=10` (env-configurable via `DB_POOL_SIZE` / `DB_MAX_OVERFLOW`), and `pool_recycle=280` (`DB_POOL_RECYCLE`).
- **GZip Response Compression (`backend/app/main.py`):** Added `GZipMiddleware(minimum_size=500)`.
- **Single-Query Auth Validation (`backend/app/security.py`):** Combined `AuthSession` and `User` lookup in `decode_and_validate_session` into a single `JOIN`.
- **Lock-Free Fast Path & Sargable Dates (`backend/app/routers/bookings.py`):**
  - Added a lock-free `LIMIT 1` check in `expire_tentative_bookings` before acquiring `with_for_update()`.
  - Removed the duplicate `expire_tentative_bookings(db)` call in `list_live_bookings`.
  - Replaced `func.date(Booking.booked_on)` with sargable datetime range bounds (`>= from_dt` and `< to_dt_exclusive`).
- **SQL Aggregate Dashboards (`super_admin.py`, `hotel_admin.py`):** Replaced full-table `_collect_all_bookings` / `_collect_property_bookings` calls in `get_dashboard` and `owner_dashboard` with SQL `COUNT` / `SUM` aggregates and `LIMIT 5` recent-booking queries.
- **N+1 Query Fixes (`settings.py`, `hotels.py`, `webhooks.py`):** Preloaded `RatePlanConfig` via `IN (...)` in `save_rateplans`, replaced per-room `COUNT` loop with `GROUP BY` in `update_hotel`, and added `selectinload(Booking.room_type)` in `webhooks.py`.

### 7. Database Optimizations & Indexes Added (`backend/app/models.py`)
Added composite index definitions to ORM `__table_args__` (not executed against live production MySQL):
- `rate_publish_logs`: `idx_rate_publish_logs_prop_time (property_id, published_at)`
- `bookings`:
  - `idx_bookings_tentative_expiry (is_tentative, state, tentative_expires_at)`
  - `idx_bookings_prop_booked_on (property_id, booked_on)`
  - `idx_bookings_prop_state_booked (property_id, state, booked_on)`
  - `idx_bookings_prop_checkin (property_id, checkin_date)`
  - `idx_bookings_prop_checkout (property_id, checkout_date)`
- `auth_sessions`: `idx_auth_sessions_user_revoked (user_id, revoked_at)`

**Non-destructive MySQL DDL for optional future maintenance window (not executed):**
```sql
CREATE INDEX idx_rate_publish_logs_prop_time ON rate_publish_logs (property_id, published_at);
CREATE INDEX idx_bookings_tentative_expiry ON bookings (is_tentative, state, tentative_expires_at);
CREATE INDEX idx_bookings_prop_booked_on ON bookings (property_id, booked_on);
CREATE INDEX idx_bookings_prop_state_booked ON bookings (property_id, state, booked_on);
CREATE INDEX idx_bookings_prop_checkin ON bookings (property_id, checkin_date);
CREATE INDEX idx_bookings_prop_checkout ON bookings (property_id, checkout_date);
CREATE INDEX idx_auth_sessions_user_revoked ON auth_sessions (user_id, revoked_at);
```

---

## 8. Before vs After Performance Measurements

### A. Frontend Production Build (Measured via `npm --prefix frontend run build`)

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Initial `index-*.js` entry bundle | 313.12 kB (95.41 kB gzip) | 60.66 kB (19.61 kB gzip) | **-80.6% raw / -79.4% gzip** |
| Shared `vendor-react-*.js` chunk | Bundled in `index` | 210.37 kB (65.72 kB gzip) | Split for long-term cache |
| Shared `vendor-icons-*.js` chunk | Bundled in `index` | 21.71 kB (8.11 kB gzip) | Split for long-term cache |
| Build time (`vite build`) | 2.74s | 2.12s | **-22.6%** |

### B. Backend Endpoint Latency & SQL Query Count (Measured in-process on 20 properties, 80 room types, 600 bookings, 200 logs, 4,480 daily rows)

| Endpoint | Before (ms) | After (ms) | Before SQL Queries | After SQL Queries | Before SQL (ms) | After SQL (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `GET /api/super-admin/dashboard` | 94.21 | **32.58** (-65.4%) | 13 | **10** | 4.82 | **1.53** |
| `GET /api/super-admin/hotels?page=1&page_size=20` | 7.37 | **5.41** (-26.6%) | 5 | **4** | 0.26 | **0.19** |
| `GET /api/super-admin/bookings?page=1&page_size=20` | 49.86 | 50.67 | 6 | **5** | 1.69 | 2.15 |
| `GET /api/hotel-admin/dashboard` | 21.37 | **19.08** (-10.7%) | 9 | 10 | 1.53 | **1.24** |
| `GET /api/hotel-admin/bookings` | 11.80 | **9.16** (-22.4%) | 6 | **5** | 0.55 | **0.48** |
| `GET /api/hotel-admin/guests` | 11.41 | **9.18** (-19.5%) | 6 | **5** | 0.45 | **0.29** |
| `GET /api/hotel-admin/reports` | 14.37 | **6.94** (-51.7%) | 6 | **5** | 0.52 | **0.19** |
| `GET /api/rooms/inventory` | 16.28 | **11.67** (-28.3%) | 6 | **5** | 0.74 | **0.40** |
| `GET /api/rates` | 28.48 | **14.31** (-49.8%) | 8 | **7** | 1.74 | **0.54** |
| `GET /api/bookings/live?page=1&page_size=20` | 34.76 | **14.77** (-57.5%) | 8 | **6** | 2.21 | **0.97** |
| `GET /api/logs/rate-publishes?page=1&page_size=20` | 16.81 | **12.67** (-24.6%) | 6 | **5** | 0.77 | **0.57** |
| `GET /api/auth/users` | 10.81 | **7.33** (-32.2%) | 3 | **2** | 0.34 | **0.18** |

*Note: Over a remote MySQL connection (Render → MySQL with ~10–30ms RTT per query), reducing 1–3 SQL round-trips per request and compressing JSON payloads via `GZipMiddleware` is estimated to save an additional ~20–90ms+ per request beyond the in-process SQLite benchmark above.*

---

## 9. Test Results

- **Backend Unit Tests** (`backend\venv\Scripts\python.exe -m unittest discover -s backend\tests -v`):
  - **30 / 30 passed** (`test_aiosell`: 13, `test_cors`: 4, `test_hotel_access_mode`: 8, `test_onboarding_slug_category`: 5) — **0 failed, 0 skipped** (`5.601s`).
- **Frontend Lint** (`npm --prefix frontend run lint`):
  - **0 errors**, 13 pre-existing warnings (`128ms`).
- **Frontend Production Build** (`npm --prefix frontend run build`):
  - **Passed** (`2.12s`).

---

## 10. Remaining Bottlenecks, Risks & Recommended Future Improvements

1. **Production MySQL Indexes:** The new composite indexes in `backend/app/models.py` are not yet applied to the live MySQL database (left untouched per safety rules). Apply the `CREATE INDEX` statements above during a low-traffic window for full MySQL query-plan gains.
2. **Synchronous Aiosell HTTP Calls:** `rooms.py`, `rates.py`, and `bulk.py` still perform synchronous Aiosell HTTP pushes inside request handlers (`aiosell_timeout_seconds=20`). Moving outbound Aiosell syncs to a background queue/worker would eliminate external API latency from save requests.
3. **Render Cold Starts:** On Render free/starter tiers, cold starts cannot be eliminated in application code alone; keeping a warm health-check ping on `/api/health` or upgrading to an always-on instance avoids cold-start latency.
4. **Full SQL Pagination for Mixed Live+Legacy Bookings:** `super_admin.py:list_all_bookings` and `hotel_admin.py:owner_bookings` still merge live `bookings` and legacy `reservations` in Python; once legacy `reservations` are retired or unified, full SQL `LIMIT/OFFSET` + `WHERE` search can replace in-memory merging.
