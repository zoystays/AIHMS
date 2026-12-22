import { useCallback, useEffect, useState } from 'react';
import { CalendarCheck, CheckCircle2, Globe, Search, Settings, XCircle } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import StatusBadge from '../../components/common/StatusBadge';
import { TableSkeleton } from '../../components/common/Skeleton';
import BookingEngineCmsTab from '../../components/hotel/BookingEngineCmsTab';

const STATUS_VARIANTS = {
  pending: 'orange',
  confirmed: 'green',
  cancelled: 'red',
};

const STATUS_LABELS = {
  pending: 'Pending',
  confirmed: 'Confirmed',
  cancelled: 'Cancelled',
};

export default function HotelBookingEnginePage() {
  const { selectedPropertyId } = useAuth();
  const [bookings, setBookings] = useState([]);
  const [propertyName, setPropertyName] = useState('');
  const [readOnly, setReadOnly] = useState(false);
  const [statusFilter, setStatusFilter] = useState('all');
  const [activeTab, setActiveTab] = useState('bookings');
  const [search, setSearch] = useState('');
  const debouncedSearch = useDebouncedValue(search, 250);
  const [loading, setLoading] = useState(true);
  const [actingId, setActingId] = useState('');
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const loadBookings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await hotelOwnerApi.getBookingEngineBookings({
        search: debouncedSearch,
        status: statusFilter,
      });
      setBookings(res?.bookings || []);
      setPropertyName(res?.property_name || '');
      setReadOnly(Boolean(res?.read_only));
    } catch (err) {
      setError(err?.message || 'Failed to load Booking Engine bookings.');
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, statusFilter, selectedPropertyId]);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  const handleConfirm = async (bookingId) => {
    if (actingId) return;
    setActingId(bookingId);
    setError('');
    setSuccessMsg('');
    try {
      await hotelOwnerApi.confirmBookingEngineBooking(bookingId);
      setSuccessMsg(`Booking #${bookingId} confirmed.`);
      await loadBookings();
    } catch (err) {
      setError(err?.message || 'Failed to confirm booking.');
    } finally {
      setActingId('');
    }
  };

  const handleCancel = async (bookingId) => {
    if (actingId) return;
    setActingId(bookingId);
    setError('');
    setSuccessMsg('');
    try {
      await hotelOwnerApi.cancelBookingEngineBooking(bookingId);
      setSuccessMsg(`Booking #${bookingId} cancelled and inventory restored.`);
      await loadBookings();
    } catch (err) {
      setError(err?.message || 'Failed to cancel booking.');
    } finally {
      setActingId('');
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <Globe className="w-5 h-5 text-[#0E63C6]" />
            <span>Booking Engine</span>
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {propertyName
              ? `${propertyName} · Direct website Booking Engine reservations`
              : 'Direct website Booking Engine reservations'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-lg mr-2">
            <button
              type="button"
              onClick={() => setActiveTab('bookings')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-semibold cursor-pointer ${
                activeTab === 'bookings' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
              }`}
            >
              <CalendarCheck className="w-3.5 h-3.5" />
              Reservations
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('website')}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-semibold cursor-pointer ${
                activeTab === 'website' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'
              }`}
            >
              <Settings className="w-3.5 h-3.5" />
              Website &amp; Content
            </button>
          </div>
          {activeTab === 'bookings' && (
          <>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search booking ID, guest, room..."
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-[#0E63C6] w-56"
            />
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {['all', 'pending', 'confirmed', 'cancelled'].map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setStatusFilter(tab)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize transition-colors cursor-pointer ${
                  statusFilter === tab
                    ? 'bg-[#0E63C6] text-white'
                    : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
          </>
          )}
        </div>
      </div>

      {activeTab === 'website' ? (
        <BookingEngineCmsTab selectedPropertyId={selectedPropertyId} readOnly={readOnly} />
      ) : (
      <>

      {error && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700"
        >
          {error}
        </div>
      )}

      {successMsg && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs font-medium text-emerald-700">
          {successMsg}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[1040px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Booking ID</th>
                <th className="py-3 px-4">Guest</th>
                <th className="py-3 px-4">Property &amp; Room</th>
                <th className="py-3 px-4">Stay Dates</th>
                <th className="py-3 px-4">Plan &amp; Occupancy</th>
                <th className="py-3 px-4 text-right">Amount</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Booked On</th>
                {!readOnly && <th className="py-3 px-4 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={readOnly ? 8 : 9} className="p-0">
                    <TableSkeleton rows={5} cols={readOnly ? 8 : 9} />
                  </td>
                </tr>
              ) : bookings.length === 0 ? (
                <tr>
                  <td colSpan={readOnly ? 8 : 9} className="py-10 text-center text-sm text-slate-500">
                    No Booking Engine reservations found for this property.
                  </td>
                </tr>
              ) : (
                bookings.map((b) => {
                  const isActing = actingId === b.booking_id;
                  const statusKey = b.status || 'pending';
                  return (
                    <tr key={b.id || b.booking_id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3.5 px-4 font-bold text-[#1D63C6]">
                        <span className="inline-flex items-center gap-1.5">
                          <CalendarCheck className="w-3.5 h-3.5 shrink-0" />
                          <span className="font-mono text-xs">{b.booking_id}</span>
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-slate-900">{b.customer_name}</div>
                        <div className="text-[11.5px] text-slate-500">
                          {b.customer_phone || b.customer_email}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-900">{b.room_name || 'Room'}</div>
                        <div className="text-[11.5px] text-slate-500">{b.property_name}</div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">
                        <div>
                          {b.checkin_date} → {b.checkout_date}
                        </div>
                        <div className="text-[11.5px] text-slate-400">
                          {b.num_room_nights} room-night(s) · {b.pax} guest(s)
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-800">
                          {b.meal_plan || '—'}
                          {b.occupancy_code ? ` · ${b.occupancy_code}` : ''}
                        </div>
                        <div className="text-[11px] text-slate-400 truncate max-w-[180px]">
                          {b.rate_plan_name}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-right font-bold text-slate-900">
                        ₹{Number(b.total_price || b.amount_after_tax || 0).toLocaleString('en-IN')}
                      </td>
                      <td className="py-3.5 px-4">
                        <StatusBadge
                          label={STATUS_LABELS[statusKey] || statusKey}
                          variant={STATUS_VARIANTS[statusKey] || 'gray'}
                        />
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-500">
                        {b.booked_on ? b.booked_on.slice(0, 10) : '—'}
                      </td>
                      {!readOnly && (
                        <td className="py-3.5 px-4 text-right">
                          <div className="inline-flex items-center justify-end gap-2">
                            {b.can_confirm && (
                              <button
                                type="button"
                                disabled={Boolean(actingId)}
                                onClick={() => handleConfirm(b.booking_id)}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
                              >
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                <span>{isActing ? 'Processing...' : 'Confirm'}</span>
                              </button>
                            )}
                            {b.can_cancel && (
                              <button
                                type="button"
                                disabled={Boolean(actingId)}
                                onClick={() => handleCancel(b.booking_id)}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-red-50 hover:bg-red-100 border border-red-200 disabled:opacity-50 text-red-700 text-xs font-semibold cursor-pointer"
                              >
                                <XCircle className="w-3.5 h-3.5" />
                                <span>{isActing ? 'Processing...' : 'Cancel'}</span>
                              </button>
                            )}
                            {!b.can_confirm && !b.can_cancel && (
                              <span className="text-[11px] text-slate-400">—</span>
                            )}
                          </div>
                        </td>
                      )}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
      </>
      )}
    </div>
  );
}
