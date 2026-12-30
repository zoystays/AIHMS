import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Save } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import StatusBadge from '../../components/common/StatusBadge';
import BookingConfirmationModal from '../../components/hotel/BookingConfirmationModal';
import ReservationEnhancementsPanel from '../../components/hotel/ReservationEnhancementsPanel';
import { PageContentSkeleton } from '../../components/common/Skeleton';

function PageState({ loading, error, showHotelsLink = false, children }) {
  if (loading) {
    return <PageContentSkeleton />;
  }
  if (error) {
    return (
      <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-xs font-medium text-red-700 flex flex-wrap items-center justify-between gap-2">
        <span>{error}</span>
        {showHotelsLink && (
          <Link
            to="/property/hotels"
            className="px-3 py-1 rounded bg-red-700 text-white text-[11px] font-semibold hover:bg-red-800"
          >
            View My Hotels
          </Link>
        )}
      </div>
    );
  }
  return children;
}

export function HotelDashboardOverview() {
  const { selectedPropertyId, hotelAccess, isHotelOwner, isSuperAdminHotelMode } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    setError('');
    hotelOwnerApi
      .getDashboard()
      .then(setData)
      .catch((e) => setError(e?.message || 'Failed to load dashboard.'))
      .finally(() => setLoading(false));
  }, [selectedPropertyId, hotelAccess?.property_id]);

  const k = data?.kpis || {};
  const systemUpdates = data?.system_updates || [];
  const todaysTasks = data?.todays_tasks || [];
  const todaysBookings = data?.todays_bookings_table || [];

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900">
          {data?.property?.name || 'Dashboard Overview'}
        </h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          {data?.property?.city
            ? `${data.property.city} · ${data?.property?.timezone || 'Asia/Kolkata'}`
            : 'Property overview'}
        </p>
      </div>

      <PageState loading={loading} error={error} showHotelsLink={isHotelOwner && !isSuperAdminHotelMode}>
        {/* 6 Dynamic KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-[#1D63C6]">Today&apos;s Bookings</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{k.todays_bookings ?? 0}</div>
          </div>
          <div className="bg-[#EAF9F0] rounded-xl border border-[#C6F0D8] p-4">
            <div className="text-xs font-semibold text-[#15803D]">Today&apos;s Earning</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              ₹{Number(k.todays_earning || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="bg-[#FDF2EA] rounded-xl border border-[#FCD9BD] p-4">
            <div className="text-xs font-semibold text-[#C2410C]">Today&apos;s Check Out</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{k.todays_check_out ?? 0}</div>
          </div>
          <div className="bg-[#EFF6FF] rounded-xl border border-[#BFDBFE] p-4">
            <div className="text-xs font-semibold text-[#1D4ED8]">Today&apos;s Check In</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{k.todays_check_in ?? 0}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs font-semibold text-slate-700">Current Month Bookings</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {k.current_month_bookings ?? 0}
            </div>
          </div>
          <div className="bg-[#F6EEFC] rounded-xl border border-[#E9D5FF] p-4">
            <div className="text-xs font-semibold text-[#7E22CE]">Current Month Earning</div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              ₹{Number(k.current_month_earning || 0).toLocaleString('en-IN')}
            </div>
          </div>
        </div>

        {/* System Updates & Today's Tasks */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <h2 className="text-[15px] font-bold text-slate-900 mb-3">System Updates</h2>
            {systemUpdates.length === 0 ? (
              <p className="text-xs text-slate-500">No system updates or announcements at this time.</p>
            ) : (
              <div className="space-y-2.5">
                {systemUpdates.map((u, idx) => (
                  <div key={u.id || idx} className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs font-bold text-slate-900">{u.title}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{u.published_at}</div>
                    <div className="text-xs text-slate-700 mt-1">{u.content}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <h2 className="text-[15px] font-bold text-slate-900 mb-3">Today&apos;s Tasks</h2>
            {todaysTasks.length === 0 ? (
              <p className="text-xs text-slate-500">No pending operational tasks for today.</p>
            ) : (
              <div className="max-h-60 overflow-y-auto pr-1 space-y-2">
                {todaysTasks.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      if (t.route) {
                        navigate(t.route);
                      } else if (t.id === 'missing-ota-mapping') {
                        navigate('/property/ota');
                      } else {
                        navigate('/property/reservations');
                      }
                    }}
                    className={`w-full text-left px-3 py-2.5 rounded-lg border text-xs flex items-center justify-between gap-2 cursor-pointer hover:opacity-90 transition-opacity ${
                      t.severity === 'warning' || t.status === 'attention'
                        ? 'bg-amber-50 border-amber-200 text-amber-900'
                        : 'bg-blue-50 border-blue-200 text-slate-800'
                    }`}
                  >
                    <span className="font-semibold">{t.title}</span>
                    <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-white/80 text-slate-600 shrink-0">
                      {t.category}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Today's Bookings Table */}
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-[15px] font-bold text-slate-900 mb-3">Today&apos;s Bookings</h2>
          {todaysBookings.length === 0 ? (
            <p className="text-sm text-slate-500">No bookings scheduled or created today for this property.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-[13px] min-w-[780px]">
                <thead>
                  <tr className="border-b border-slate-200 text-xs text-slate-500 uppercase">
                    <th className="py-2 pr-3">Booking ID</th>
                    <th className="py-2 px-3">Source</th>
                    <th className="py-2 px-3">Guest Name</th>
                    <th className="py-2 px-3">Check In</th>
                    <th className="py-2 px-3">Check Out</th>
                    <th className="py-2 px-3">Room Name</th>
                    <th className="py-2 px-3">Room Assigned</th>
                    <th className="py-2 pl-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {todaysBookings.map((b) => (
                    <tr key={b.id || b.booking_id}>
                      <td className="py-2.5 pr-3 font-semibold text-[#1D63C6]">#{b.booking_id}</td>
                      <td className="py-2.5 px-3 text-slate-700">{b.source}</td>
                      <td className="py-2.5 px-3 font-medium text-slate-900">{b.guest_name}</td>
                      <td className="py-2.5 px-3 text-slate-600">{b.check_in}</td>
                      <td className="py-2.5 px-3 text-slate-600">{b.check_out}</td>
                      <td className="py-2.5 px-3 text-slate-700">{b.room_name}</td>
                      <td className="py-2.5 px-3 text-slate-600">{b.room_assigned}</td>
                      <td className="py-2.5 pl-3">
                        <StatusBadge
                          label={b.status}
                          variant={b.status === 'cancelled' ? 'red' : 'green'}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </PageState>
    </div>
  );
}

export function HotelMyPropertyPage() {
  const [prop, setProp] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getProperty()
      .then(setProp)
      .catch((e) => setError(e?.message || 'Failed to load property details.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5 max-w-4xl">
      <h1 className="text-[22px] font-bold text-slate-900">My Property</h1>
      <PageState loading={loading} error={error}>
        {prop && (
          <div className="bg-white rounded-xl border border-slate-200 p-6 grid grid-cols-1 sm:grid-cols-2 gap-4 text-[13px]">
            <div>
              <div className="text-xs text-slate-500">Property Name</div>
              <div className="font-semibold text-slate-900 mt-0.5">{prop.name}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">City / State</div>
              <div className="font-semibold text-slate-900 mt-0.5">
                {prop.city}
                {prop.settings?.state ? `, ${prop.settings.state}` : ''}
              </div>
            </div>
            <div className="sm:col-span-2">
              <div className="text-xs text-slate-500">Address</div>
              <div className="text-slate-800 mt-0.5">{prop.settings?.address || '—'}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Currency &amp; Timezone</div>
              <div className="font-medium text-slate-800 mt-0.5">
                {prop.settings?.currency} · {prop.settings?.timezone}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Contact</div>
              <div className="font-medium text-slate-800 mt-0.5">
                {prop.settings?.phone || '—'} · {prop.settings?.email || '—'}
              </div>
            </div>
          </div>
        )}
      </PageState>
    </div>
  );
}

export function HotelRoomsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getRooms()
      .then(setData)
      .catch((e) => setError(e?.message || 'Failed to load rooms.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <h1 className="text-[22px] font-bold text-slate-900">Rooms</h1>
      <PageState loading={loading} error={error}>
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-xs font-semibold text-slate-500 uppercase">
                <th className="py-3 px-4">Room Type</th>
                <th className="py-3 px-4">Room Code</th>
                <th className="py-3 px-4">Number of Rooms</th>
                <th className="py-3 px-4">Available Rooms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.rooms || []).map((r) => (
                <tr key={r.id}>
                  <td className="py-3 px-4 font-semibold text-slate-900">{r.name}</td>
                  <td className="py-3 px-4 font-mono text-xs text-slate-600">{r.code}</td>
                  <td className="py-3 px-4">{r.total_rooms}</td>
                  <td className="py-3 px-4 font-semibold text-[#15803D]">{r.available_today}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </PageState>
    </div>
  );
}

export function HotelRatesPage() {
  const { selectedPropertyId } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [edits, setEdits] = useState({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState('');

  const loadRates = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await hotelOwnerApi.getRates();
      setData(res);
      setEdits({});
    } catch (e) {
      setError(e?.message || 'Failed to load rates.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRates();
  }, [selectedPropertyId, loadRates]);

  const groupedRates = useMemo(() => {
    const roomMap = new Map();
    for (const rp of data?.rates || []) {
      const roomKey = rp.room_code || rp.room_name || 'ROOM';
      const mealPlan = (rp.meal_plan || '—').toUpperCase();
      if (!roomMap.has(roomKey)) {
        roomMap.set(roomKey, new Map());
      }
      const mealMap = roomMap.get(roomKey);
      if (!mealMap.has(mealPlan)) {
        mealMap.set(mealPlan, {
          ...rp,
          mealPlan,
          groupKey: `${roomKey}|${mealPlan}`,
          planIds: [rp.id],
        });
      } else {
        mealMap.get(mealPlan).planIds.push(rp.id);
      }
    }

    const rows = [];
    let roomGroupIndex = 0;
    for (const mealMap of roomMap.values()) {
      const mealItems = Array.from(mealMap.values());
      if (mealItems.length === 0) continue;
      mealItems.forEach((item, idx) => {
        const isNewRoomGroup = idx === 0 && roomGroupIndex > 0;
        rows.push({
          ...item,
          roomRowSpan: idx === 0 ? mealItems.length : 0,
          isNewRoomGroup,
        });
      });
      roomGroupIndex += 1;
    }
    return rows;
  }, [data]);

  const dirtyCount = Object.keys(edits).length;

  const handleBaseRateChange = (groupKey, originalRate, rawVal) => {
    setSaveError('');
    setSaveSuccess('');
    if (rawVal === '') {
      setEdits((prev) => ({ ...prev, [groupKey]: '' }));
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > 10000000) {
      setSaveError('Base Rate must be an integer between 0 and 10,000,000.');
      return;
    }
    setEdits((prev) => {
      const next = { ...prev };
      if (num === Number(originalRate ?? 0)) {
        delete next[groupKey];
      } else {
        next[groupKey] = num;
      }
      return next;
    });
  };

  const handleSave = async () => {
    setSaveError('');
    setSaveSuccess('');
    const updates = [];
    for (const row of groupedRates) {
      if (!(row.groupKey in edits)) continue;
      const val = edits[row.groupKey];
      const num = Number(val);
      if (val === '' || !Number.isInteger(num) || num < 0 || num > 10000000) {
        setSaveError(
          `Invalid Base Rate for ${row.room_name} (${row.mealPlan}). Must be 0–10,000,000.`
        );
        return;
      }
      for (const planId of row.planIds) {
        updates.push({ rate_plan_id: planId, base_rate: num });
      }
    }
    if (updates.length === 0) return;

    setSaving(true);
    try {
      await hotelOwnerApi.updateBaseRates(updates);
      await loadRates();
      setSaveSuccess('Base rates updated successfully.');
    } catch (e) {
      setSaveError(e?.message || 'Failed to update base rates.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <h1 className="text-[22px] font-bold text-slate-900">Rates</h1>
        <button
          type="button"
          disabled={saving || dirtyCount === 0}
          onClick={handleSave}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer self-start sm:self-auto"
        >
          <Save className="w-3.5 h-3.5" />
          <span>{saving ? 'Saving...' : dirtyCount > 0 ? `Save (${dirtyCount})` : 'Save'}</span>
        </button>
      </div>

      {saveError && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700"
        >
          {saveError}
        </div>
      )}

      {saveSuccess && (
        <div className="rounded-lg border px-4 py-2.5 text-xs font-medium flex items-center gap-2 bg-emerald-50 border-emerald-200 text-emerald-700">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{saveSuccess}</span>
        </div>
      )}

      <PageState loading={loading} error={error}>
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px] min-w-[520px]">
              <thead>
                <tr className="border-b border-slate-200 bg-[#F8FAFC] text-xs font-semibold text-slate-500 uppercase">
                  <th className="py-3 px-4 border-r border-slate-200">Room Type</th>
                  <th className="py-3 px-4 border-r border-slate-200">Meal Plan</th>
                  <th className="py-3 px-4 text-right">Base Rate (INR)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {groupedRates.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="py-10 text-center text-sm text-slate-500">
                      No rate plans found for this property.
                    </td>
                  </tr>
                ) : (
                  groupedRates.map((rp) => {
                    const isDirty = rp.groupKey in edits;
                    const currentVal = isDirty ? edits[rp.groupKey] : (rp.base_rate ?? 0);
                    return (
                      <tr
                        key={rp.groupKey}
                        className={`hover:bg-slate-50/70 transition-colors ${
                          rp.isNewRoomGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                        }`}
                      >
                        {rp.roomRowSpan > 0 && (
                          <td
                            rowSpan={rp.roomRowSpan}
                            className={`py-3.5 px-4 align-middle bg-white border-r border-slate-200 ${
                              rp.isNewRoomGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                            }`}
                          >
                            <div className="font-semibold text-slate-900">{rp.room_name}</div>
                            {rp.room_code && (
                              <div className="text-[11px] text-slate-500 mt-0.5">{rp.room_code}</div>
                            )}
                          </td>
                        )}
                        <td
                          className={`py-3.5 px-4 border-r border-slate-200 font-semibold text-slate-800 ${
                            rp.isNewRoomGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                          }`}
                        >
                          <div>{rp.mealPlan}</div>
                          {(rp.rate_plan_code || rp.code) && (
                            <div className="font-mono text-[11px] font-normal text-slate-500 mt-0.5">
                              {rp.rate_plan_code || rp.code}
                            </div>
                          )}
                        </td>
                        <td
                          className={`py-2.5 px-4 text-right ${
                            rp.isNewRoomGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                          }`}
                        >
                          <input
                            type="number"
                            min={0}
                            max={10000000}
                            step={1}
                            value={currentVal}
                            onChange={(e) =>
                              handleBaseRateChange(rp.groupKey, rp.base_rate, e.target.value)
                            }
                            aria-label={`${rp.room_name} ${rp.mealPlan} base rate`}
                            className={`w-28 px-2.5 py-1.5 text-right rounded-lg border text-xs font-bold focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 ${
                              isDirty
                                ? 'border-[#0E63C6] bg-blue-50/60 text-[#0E63C6]'
                                : 'border-slate-200 bg-white text-[#1D63C6]'
                            }`}
                          />
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      </PageState>
    </div>
  );
}

export function HotelReservationsPage() {
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [bookings, setBookings] = useState([]);
  const [activeBooking, setActiveBooking] = useState(null);
  const [enhancementsBooking, setEnhancementsBooking] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getBookings()
      .then((res) => setBookings(res?.bookings || []))
      .catch((e) => setError(e?.message || 'Failed to load reservations.'))
      .finally(() => setLoading(false));
  }, []);

  const filteredBookings = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return bookings;
    return bookings.filter((b) => {
      const ref = String(b.booking_reference || b.reservation_id || b.booking_id || b.id || '').toLowerCase();
      const guest = String(b.customer_name || b.guest_name || '').toLowerCase();
      const idStr = String(b.id || '').toLowerCase();
      return ref.includes(q) || guest.includes(q) || idStr.includes(q);
    });
  }, [bookings, search]);

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <h1 className="text-[22px] font-bold text-slate-900">Reservations</h1>
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by booking ID, reference, or guest..."
          className="w-full sm:w-72 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
        />
      </div>
      <PageState loading={loading} error={error}>
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px] min-w-[700px]">
              <thead>
                <tr className="border-b border-slate-200 bg-[#F8FAFC] text-xs font-semibold text-slate-500 uppercase">
                  <th className="py-3 px-4">Booking ID</th>
                  <th className="py-3 px-4">Channel</th>
                  <th className="py-3 px-4">Check-in</th>
                  <th className="py-3 px-4">Check-out</th>
                  <th className="py-3 px-4">Amount</th>
                  <th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bookings.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-slate-500">
                      No reservations found.
                    </td>
                  </tr>
                ) : (
                  filteredBookings.map((b) => (
                    <tr key={b.id}>
                      <td className="py-3 px-4 font-semibold text-[#1D63C6]">
                        <button type="button" onClick={() => setActiveBooking(b)} className="hover:underline">
                          {b.booking_id || b.id}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEnhancementsBooking(b)}
                          className="ml-2 px-2 py-0.5 rounded bg-blue-50 hover:bg-blue-100 text-[#0E63C6] border border-blue-200 text-[11px] font-semibold"
                        >
                          Guests &amp; Remarks
                        </button>
                      </td>
                      <td className="py-3 px-4">{b.channel}</td>
                      <td className="py-3 px-4 text-slate-600">{b.checkin_date}</td>
                      <td className="py-3 px-4 text-slate-600">{b.checkout_date}</td>
                      <td className="py-3 px-4 font-semibold">
                        ₹{Number(b.amount_after_tax || 0).toLocaleString('en-IN')}
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge label={b.state} variant="green" />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </PageState>
      {activeBooking && (
        <BookingConfirmationModal
          booking={activeBooking}
          property={null}
          onClose={() => setActiveBooking(null)}
        />
      )}
      {enhancementsBooking && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-3xl max-h-[85vh] overflow-y-auto rounded-2xl bg-white shadow-xl border border-slate-200 p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Reservation #{enhancementsBooking.booking_id || enhancementsBooking.id} — Guests &amp; Remarks
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setEnhancementsBooking(null)}
                className="px-2.5 py-1 rounded-lg text-xs font-semibold text-slate-600 hover:bg-slate-100"
              >
                Close
              </button>
            </div>
            <ReservationEnhancementsPanel booking={enhancementsBooking} />
          </div>
        </div>
      )}
    </div>
  );
}

export function HotelGuestsPage() {
  const [guests, setGuests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getGuests()
      .then((res) => setGuests(res?.guests || []))
      .catch((e) => setError(e?.message || 'Failed to load guests.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <h1 className="text-[22px] font-bold text-slate-900">Guests</h1>
      <PageState loading={loading} error={error}>
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-xs font-semibold text-slate-500 uppercase">
                <th className="py-3 px-4">Name</th>
                <th className="py-3 px-4">Email</th>
                <th className="py-3 px-4">Phone</th>
                <th className="py-3 px-4">Stays</th>
                <th className="py-3 px-4 text-right">Total Spent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {guests.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-500">
                    No guest records found.
                  </td>
                </tr>
              ) : (
                guests.map((g, idx) => (
                  <tr key={idx}>
                    <td className="py-3 px-4 font-semibold text-slate-900">{g.name}</td>
                    <td className="py-3 px-4 text-slate-600">{g.email || '—'}</td>
                    <td className="py-3 px-4 text-slate-600">{g.phone || '—'}</td>
                    <td className="py-3 px-4">{g.stays}</td>
                    <td className="py-3 px-4 text-right font-bold">
                      ₹{Number(g.total_spent || 0).toLocaleString('en-IN')}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </PageState>
    </div>
  );
}

export function HotelReportsPage() {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getReports()
      .then(setReport)
      .catch((e) => setError(e?.message || 'Failed to load reports.'))
      .finally(() => setLoading(false));
  }, []);

  const s = report?.summary || {};

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <h1 className="text-[22px] font-bold text-slate-900">Reports</h1>
      <PageState loading={loading} error={error}>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="text-xs text-slate-500">Active Bookings</div>
            <div className="mt-1 text-2xl font-bold">{s.total_bookings ?? 0}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="text-xs text-slate-500">Gross Revenue</div>
            <div className="mt-1 text-2xl font-bold">
              ₹{Number(s.total_revenue || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="text-xs text-slate-500">Net Revenue</div>
            <div className="mt-1 text-2xl font-bold text-[#15803D]">
              ₹{Number(s.net_revenue || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <div className="text-xs text-slate-500">ADR</div>
            <div className="mt-1 text-2xl font-bold">
              ₹{Number(s.adr || 0).toLocaleString('en-IN')}
            </div>
          </div>
        </div>
      </PageState>
    </div>
  );
}

export function HotelProfilePage() {
  const [form, setForm] = useState({ full_name: '', phone_number: '', email: '', property_name: '' });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    hotelOwnerApi
      .getProfile()
      .then((res) =>
        setForm({
          full_name: res.full_name || '',
          phone_number: res.phone_number || '',
          email: res.email || '',
          property_name: res.property_name || '',
        })
      )
      .catch((e) => setError(e?.message || 'Failed to load profile.'))
      .finally(() => setLoading(false));
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSaved(false);
    try {
      await hotelOwnerApi.updateProfile({
        full_name: form.full_name,
        phone_number: form.phone_number,
      });
      setSaved(true);
    } catch (err) {
      setError(err?.message || 'Failed to update profile.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 max-w-2xl">
      <h1 className="text-[22px] font-bold text-slate-900">Profile / Account Settings</h1>
      <PageState loading={loading} error={error}>
        {saved && (
          <div className="rounded-lg bg-[#E6F7EE] border border-[#C6F0D8] px-4 py-2.5 text-xs font-semibold text-[#15803D]">
            Profile updated successfully.
          </div>
        )}
        <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 p-6 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
            <input
              type="text"
              required
              value={form.full_name}
              onChange={(e) => setForm((p) => ({ ...p, full_name: e.target.value }))}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-[#F8FAFC]"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
            <input
              type="text"
              value={form.phone_number}
              onChange={(e) => setForm((p) => ({ ...p, phone_number: e.target.value }))}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-[#F8FAFC]"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Email (Read-Only)</label>
            <input
              type="text"
              readOnly
              value={form.email}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-slate-50 text-slate-500"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned Property</label>
            <input
              type="text"
              readOnly
              value={form.property_name}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-slate-50 text-slate-500"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] text-white text-xs font-semibold cursor-pointer"
          >
            {saving ? 'Saving...' : 'Save Profile'}
          </button>
        </form>
      </PageState>
    </div>
  );
}
