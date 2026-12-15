import { useEffect, useState } from 'react';
import { platformApi } from '../../services/api';
import { usePlatformAuth } from '../../context/PlatformAuthContext';
import { DashboardSkeleton, TableSkeleton } from '../../components/common/Skeleton';
import StatusBadge from '../../components/common/StatusBadge';

export function PlatformDashboardPage() {
  const { subUser, hasPermission, permissions } = usePlatformAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const canViewDashboard = hasPermission('dashboard.view');

  useEffect(() => {
    if (!canViewDashboard) {
      setLoading(false);
      return;
    }
    platformApi
      .getDashboard()
      .then(setData)
      .catch((e) => setError(e?.message || 'Failed to load platform dashboard.'))
      .finally(() => setLoading(false));
  }, [canViewDashboard]);

  if (!canViewDashboard) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-2 max-w-3xl">
        <h1 className="text-lg font-bold text-slate-900">Welcome, {subUser?.full_name}</h1>
        <p className="text-xs text-slate-500">
          Your role ({subUser?.role?.name}) does not include <code>dashboard.view</code>. Use the
          sidebar to open your authorized modules.
        </p>
        <div className="flex flex-wrap gap-1.5 pt-2">
          {permissions.map((p) => (
            <span
              key={p}
              className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px] font-medium"
            >
              {p}
            </span>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900">Platform Staff Dashboard</h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          Restricted multi-property overview based on your granted permissions
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <DashboardSkeleton />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {(data?.kpis || []).map((kpi) => (
            <div key={kpi.id} className="bg-white rounded-xl border border-slate-200 p-5">
              <div className="text-xs font-semibold text-slate-500">{kpi.label}</div>
              <div className="mt-2 text-2xl font-bold text-slate-900">{kpi.value}</div>
              <div className="mt-1 text-xs text-slate-500">{kpi.subtitle}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function PlatformHotelsPage() {
  const { hasPermission } = usePlatformAuth();
  const [hotels, setHotels] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!hasPermission('hotels.view')) {
      setLoading(false);
      return;
    }
    platformApi
      .getHotels({ page: 1, pageSize: 50 })
      .then((res) => setHotels(res?.hotels || []))
      .catch((e) => setError(e?.message || 'Failed to load hotels.'))
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('hotels.view')) {
    return (
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-4 text-xs text-amber-800">
        You do not have <code>hotels.view</code> permission.
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Hotels</h1>
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={6} cols={4} />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Hotel</th>
                <th className="py-3 px-4">City</th>
                <th className="py-3 px-4">Code</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {hotels.map((h) => (
                <tr key={h.hotel_id}>
                  <td className="py-3 px-4 font-semibold text-slate-900">{h.name}</td>
                  <td className="py-3 px-4 text-slate-600">{h.city || '—'}</td>
                  <td className="py-3 px-4 font-mono text-xs">{h.property_code}</td>
                  <td className="py-3 px-4">
                    <StatusBadge label={h.is_active ? 'Active' : 'Inactive'} variant={h.is_active ? 'green' : 'gray'} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function PlatformBookingsPage() {
  const { hasPermission } = usePlatformAuth();
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!hasPermission('reservations.view')) {
      setLoading(false);
      return;
    }
    platformApi
      .getBookings({ page: 1, pageSize: 30 })
      .then((res) => setBookings(res?.bookings || []))
      .catch((e) => setError(e?.message || 'Failed to load bookings.'))
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('reservations.view')) {
    return (
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-4 text-xs text-amber-800">
        You do not have <code>reservations.view</code> permission.
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Reservations</h1>
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={6} cols={5} />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Booking ID</th>
                <th className="py-3 px-4">Hotel</th>
                <th className="py-3 px-4">Guest</th>
                <th className="py-3 px-4">Amount</th>
                <th className="py-3 px-4">State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {bookings.map((b) => (
                <tr key={b.id || b.booking_id}>
                  <td className="py-3 px-4 font-mono text-xs">{b.booking_id}</td>
                  <td className="py-3 px-4">{b.property_name}</td>
                  <td className="py-3 px-4">{b.customer_name}</td>
                  <td className="py-3 px-4 font-semibold">₹{Number(b.amount_after_tax || 0).toLocaleString('en-IN')}</td>
                  <td className="py-3 px-4">
                    <StatusBadge label={b.state} variant={b.state === 'cancelled' ? 'red' : 'green'} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function PlatformRoomsPage() {
  const { hasPermission } = usePlatformAuth();
  const [rooms, setRooms] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!hasPermission('rooms.view')) {
      setLoading(false);
      return;
    }
    platformApi
      .getRooms({ page: 1, pageSize: 30 })
      .then((res) => setRooms(res?.room_types || []))
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('rooms.view')) {
    return (
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-4 text-xs text-amber-800">
        You do not have <code>rooms.view</code> permission.
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Rooms</h1>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={6} cols={3} />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Room Type</th>
                <th className="py-3 px-4">Hotel</th>
                <th className="py-3 px-4">Total Rooms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rooms.map((r) => (
                <tr key={r.id}>
                  <td className="py-3 px-4 font-semibold">{r.name}</td>
                  <td className="py-3 px-4">{r.property_name}</td>
                  <td className="py-3 px-4">{r.total_rooms}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function PlatformLogsPage() {
  const { hasPermission } = usePlatformAuth();
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!hasPermission('logs.view')) {
      setLoading(false);
      return;
    }
    platformApi
      .getLogs({ page: 1, pageSize: 30 })
      .then((res) => setLogs(res?.logs || []))
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('logs.view')) {
    return (
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-4 text-xs text-amber-800">
        You do not have <code>logs.view</code> permission.
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Rate Publish Logs</h1>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={6} cols={3} />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Hotel</th>
                <th className="py-3 px-4">Updated Count</th>
                <th className="py-3 px-4">Published At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-3 px-4">{l.property_name}</td>
                  <td className="py-3 px-4">{l.updated_count}</td>
                  <td className="py-3 px-4 text-slate-500">{l.published_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
