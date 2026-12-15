import { useEffect, useState } from 'react';
import { hotelStaffApi } from '../../services/api';
import { useHotelStaffAuth } from '../../context/HotelStaffAuthContext';
import { PageContentSkeleton, TableSkeleton } from '../../components/common/Skeleton';
import StatusBadge from '../../components/common/StatusBadge';

function NoPerm({ perm }) {
  return (
    <div className="rounded-lg bg-amber-50 border border-amber-200 p-4 text-xs text-amber-800">
      You do not have <code>{perm}</code> permission.
    </div>
  );
}

export function HotelStaffDashboardPage() {
  const { staffUser, hasPermission, permissions } = useHotelStaffAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const canView = hasPermission('dashboard.view');

  useEffect(() => {
    if (!canView) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getDashboard()
      .then(setData)
      .catch((e) => setError(e?.message || 'Failed to load dashboard.'))
      .finally(() => setLoading(false));
  }, [canView]);

  if (!canView) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-2 max-w-3xl">
        <h1 className="text-lg font-bold text-slate-900">Welcome, {staffUser?.full_name}</h1>
        <p className="text-xs text-slate-500">
          Your role ({staffUser?.role?.name}) does not include <code>dashboard.view</code>. Use the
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

  if (loading) return <PageContentSkeleton />;
  if (error) {
    return (
      <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-xs text-red-700">
        {error}
      </div>
    );
  }

  const s = data?.summary || {};
  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900">
          {data?.property?.name || 'Hotel Staff Dashboard'}
        </h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          {data?.property?.city || ''} · Property-scoped staff overview
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="text-xs font-semibold text-[#1D63C6]">Total Rooms</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{s.total_rooms ?? 0}</div>
        </div>
        <div className="bg-[#EAF9F0] rounded-xl border border-[#C6F0D8] p-5">
          <div className="text-xs font-semibold text-[#15803D]">Available Today</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{s.available_today ?? 0}</div>
        </div>
        <div className="bg-[#FDF2EA] rounded-xl border border-[#FCD9BD] p-5">
          <div className="text-xs font-semibold text-[#C2410C]">Total Reservations</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{s.total_bookings ?? 0}</div>
        </div>
        <div className="bg-[#F6EEFC] rounded-xl border border-[#E9D5FF] p-5">
          <div className="text-xs font-semibold text-[#7E22CE]">Gross Revenue</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            ₹{Number(s.total_revenue || 0).toLocaleString('en-IN')}
          </div>
        </div>
      </div>
    </div>
  );
}

export function HotelStaffUpdateRoomsPage() {
  const { hasPermission } = useHotelStaffAuth();
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const canView = hasPermission('rooms.view');
  const canEdit = hasPermission('rooms.edit');

  useEffect(() => {
    if (!canView) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getRoomsInventory()
      .then(setGrid)
      .catch((e) => setError(e?.message || 'Failed to load room inventory.'))
      .finally(() => setLoading(false));
  }, [canView]);

  if (!canView) return <NoPerm perm="rooms.view" />;

  const handleSave = async () => {
    const updates = Object.entries(edits).map(([key, available]) => {
      const [room_type_id, stay_date] = key.split('|');
      return { room_type_id, stay_date, available_rooms: Number(available) };
    });
    if (updates.length === 0) return;
    setSaving(true);
    setError('');
    setMessage('');
    try {
      await hotelStaffApi.saveRoomsInventory({ updates });
      setEdits({});
      setMessage('Published');
      const refreshed = await hotelStaffApi.getRoomsInventory();
      setGrid(refreshed);
    } catch (e) {
      setError(e?.message || 'Failed to save inventory.');
    } finally {
      setSaving(false);
    }
  };

  const dates = grid?.dates || [];
  const rooms = grid?.room_types || [];

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <div className="flex items-center justify-between">
        <h1 className="text-[20px] font-bold text-slate-900">Update Rooms</h1>
        {canEdit && (
          <button
            type="button"
            disabled={saving || Object.keys(edits).length === 0}
            onClick={handleSave}
            className="px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
          >
            {saving ? 'Saving...' : 'Save Inventory'}
          </button>
        )}
      </div>
      {message && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2 text-xs text-emerald-700">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        {loading ? (
          <TableSkeleton rows={5} cols={6} />
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-3 px-4">Room</th>
                {dates.map((dateIso) => (
                  <th key={dateIso} className="py-3 px-3 text-center">
                    {dateIso}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rooms.map((r) => (
                <tr key={r.id}>
                  <td className="py-3 px-4 font-semibold text-slate-900">{r.name}</td>
                  {dates.map((dateIso) => {
                    const key = `${r.id}|${dateIso}`;
                    const val = edits[key] ?? grid?.inventory?.[key] ?? 0;
                    return (
                      <td key={dateIso} className="py-2 px-2 text-center">
                        <input
                          type="number"
                          min={0}
                          max={r.total_rooms}
                          disabled={!canEdit}
                          value={val}
                          onChange={(e) => setEdits((p) => ({ ...p, [key]: e.target.value }))}
                          className="w-16 px-2 py-1 text-center rounded border border-slate-200 disabled:bg-slate-50"
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function HotelStaffUpdateRatesPage() {
  const { hasPermission } = useHotelStaffAuth();
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const canView = hasPermission('rates.view');
  const canPublish = hasPermission('rates.publish');

  useEffect(() => {
    if (!canView) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getRates()
      .then(setGrid)
      .catch((e) => setError(e?.message || 'Failed to load rates.'))
      .finally(() => setLoading(false));
  }, [canView]);

  if (!canView) return <NoPerm perm="rates.view" />;

  const handlePublish = async () => {
    const updates = Object.entries(edits).map(([key, rate]) => {
      const [room_type_id, rate_plan_id, stay_date] = key.split('|');
      return { rate_plan_id, room_type_id, stay_date, rate: Number(rate) };
    });
    if (updates.length === 0) return;
    setSaving(true);
    setError('');
    setMessage('');
    try {
      await hotelStaffApi.publishRates({ updates });
      setEdits({});
      setMessage('Published');
      const refreshed = await hotelStaffApi.getRates();
      setGrid(refreshed);
    } catch (e) {
      setError(e?.message || 'Failed to publish rates.');
    } finally {
      setSaving(false);
    }
  };

  const dates = grid?.dates || [];
  const rows = [];
  for (const room of grid?.room_types || []) {
    for (const rp of room.rates || []) {
      rows.push({ room, rp });
    }
  }

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <div className="flex items-center justify-between">
        <h1 className="text-[20px] font-bold text-slate-900">Update Rates</h1>
        {canPublish && (
          <button
            type="button"
            disabled={saving || Object.keys(edits).length === 0}
            onClick={handlePublish}
            className="px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
          >
            {saving ? 'Publishing...' : 'Publish Rates'}
          </button>
        )}
      </div>
      {message && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2 text-xs text-emerald-700">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        {loading ? (
          <TableSkeleton rows={6} cols={6} />
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-3 px-4">Room / Rate Plan</th>
                {dates.map((dateIso) => (
                  <th key={dateIso} className="py-3 px-3 text-center">
                    {dateIso}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map(({ room, rp }) => (
                <tr key={`${room.id}-${rp.id}`}>
                  <td className="py-3 px-4 font-semibold text-slate-900">
                    {room.name} · {rp.label}
                  </td>
                  {dates.map((dateIso) => {
                    const editKey = `${room.id}|${rp.id}|${dateIso}`;
                    const rateKey = `${rp.id}|${dateIso}`;
                    const val = edits[editKey] ?? grid?.rates?.[rateKey] ?? rp.base ?? 0;
                    return (
                      <td key={dateIso} className="py-2 px-2 text-center">
                        <input
                          type="number"
                          min={0}
                          disabled={!canPublish}
                          value={val}
                          onChange={(e) => setEdits((p) => ({ ...p, [editKey]: e.target.value }))}
                          className="w-20 px-2 py-1 text-center rounded border border-slate-200 disabled:bg-slate-50"
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function HotelStaffReservationsPage() {
  const { hasPermission } = useHotelStaffAuth();
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const canView = hasPermission('reservations.view');
  const canEdit = hasPermission('reservations.edit');

  useEffect(() => {
    if (!canView) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getBookings()
      .then((res) => setBookings(res?.bookings || []))
      .catch((e) => setError(e?.message || 'Failed to load reservations.'))
      .finally(() => setLoading(false));
  }, [canView]);

  if (!canView) return <NoPerm perm="reservations.view" />;

  const handleCancel = async (bookingId) => {
    try {
      await hotelStaffApi.updateBookingStatus(bookingId, 'cancelled');
      setBookings((prev) =>
        prev.map((b) => (b.booking_id === bookingId ? { ...b, state: 'cancelled' } : b))
      );
    } catch (e) {
      setError(e?.message || 'Failed to update booking.');
    }
  };

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Reservations</h1>
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2 text-xs text-red-700">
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
                <th className="py-3 px-4">Guest</th>
                <th className="py-3 px-4">Dates</th>
                <th className="py-3 px-4">State</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {bookings.map((b) => (
                <tr key={b.id || b.booking_id}>
                  <td className="py-3 px-4 font-mono text-xs">{b.booking_id}</td>
                  <td className="py-3 px-4">{b.customer_name}</td>
                  <td className="py-3 px-4 text-xs text-slate-600">
                    {b.checkin_date} → {b.checkout_date}
                  </td>
                  <td className="py-3 px-4">
                    <StatusBadge label={b.state} variant={b.state === 'cancelled' ? 'red' : 'green'} />
                  </td>
                  <td className="py-3 px-4 text-right">
                    {canEdit && b.state !== 'cancelled' && (
                      <button
                        type="button"
                        onClick={() => handleCancel(b.booking_id)}
                        className="text-xs font-semibold text-red-600 hover:underline cursor-pointer"
                      >
                        Cancel
                      </button>
                    )}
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

export function HotelStaffGuestsPage() {
  const { hasPermission } = useHotelStaffAuth();
  const [guests, setGuests] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!hasPermission('guests.view')) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getGuests()
      .then((res) => setGuests(res?.guests || []))
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('guests.view')) return <NoPerm perm="guests.view" />;

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Guests</h1>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={5} cols={4} />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Name</th>
                <th className="py-3 px-4">Email</th>
                <th className="py-3 px-4">Phone</th>
                <th className="py-3 px-4">Stays</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {guests.map((g, i) => (
                <tr key={`${g.email}-${i}`}>
                  <td className="py-3 px-4 font-semibold">{g.name}</td>
                  <td className="py-3 px-4">{g.email || '—'}</td>
                  <td className="py-3 px-4">{g.phone || '—'}</td>
                  <td className="py-3 px-4">{g.total_stays}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function HotelStaffReportsPage() {
  const { hasPermission } = useHotelStaffAuth();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!hasPermission('reports.view')) {
      setLoading(false);
      return;
    }
    hotelStaffApi
      .getReports()
      .then(setReport)
      .finally(() => setLoading(false));
  }, [hasPermission]);

  if (!hasPermission('reports.view')) return <NoPerm perm="reports.view" />;
  if (loading) return <PageContentSkeleton />;

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <h1 className="text-[20px] font-bold text-slate-900">Property Reports</h1>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="text-xs font-semibold text-slate-500">Gross Revenue</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            ₹{Number(report?.gross_revenue || 0).toLocaleString('en-IN')}
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="text-xs font-semibold text-slate-500">Total Bookings</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{report?.total_bookings ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="text-xs font-semibold text-slate-500">Cancelled Bookings</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {report?.cancelled_bookings ?? 0}
          </div>
        </div>
      </div>
    </div>
  );
}
