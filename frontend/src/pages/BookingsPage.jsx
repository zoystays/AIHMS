import { useCallback, useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Building2, CalendarCheck } from 'lucide-react';
import { adminApi } from '../services/api';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';

const STATE_VARIANTS = {
  confirmed: 'green',
  new: 'blue',
  checked_in: 'green',
  checked_out: 'gray',
  cancelled: 'red',
  noshow: 'orange',
  no_show: 'orange',
};

const PAYMENT_VARIANTS = {
  paid: 'green',
  partial: 'orange',
  partially_paid: 'orange',
  unpaid: 'red',
  pending: 'orange',
};

export default function BookingsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const debouncedSearch = useDebouncedValue(searchQuery, 250);
  const [bookings, setBookings] = useState([]);
  const [hotels, setHotels] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [hotelFilter, setHotelFilter] = useState('');

  useEffect(() => {
    adminApi
      .getHotels({ page: 1, pageSize: 100 })
      .then((res) => setHotels(res?.hotels || []))
      .catch(() => {});
  }, []);

  const loadBookings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await adminApi.getBookings({
        search: debouncedSearch,
        propertyId: hotelFilter,
        status: statusFilter,
        page,
        pageSize: 20,
      });
      setBookings(res?.bookings || []);
      setTotal(res?.total || 0);
    } catch (err) {
      setError(err?.message || 'Failed to load reservations.');
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, hotelFilter, statusFilter, page]);

  useEffect(() => {
    setPage(1);
  }, [debouncedSearch, hotelFilter, statusFilter]);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  const updateState = async (bookingId, nextState) => {
    setError('');
    try {
      const res = await adminApi.updateBookingStatus(bookingId, nextState);
      setBookings((prev) =>
        prev.map((b) =>
          b.booking_id === bookingId ? { ...b, state: res.state || nextState } : b
        )
      );
    } catch (err) {
      setError(err?.message || 'Failed to update booking status.');
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Reservations &amp; Live Bookings
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {total} reservation(s) across authorized properties
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Building2 className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <select
              value={hotelFilter}
              onChange={(e) => {
                setPage(1);
                setHotelFilter(e.target.value);
              }}
              aria-label="Filter by hotel"
              className="pl-8 pr-7 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#0E63C6] cursor-pointer"
            >
              <option value="">All Hotels / Properties</option>
              {hotels.map((h) => (
                <option key={h.hotel_id} value={h.hotel_id}>
                  {h.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {['all', 'confirmed', 'new', 'cancelled'].map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => {
                  setPage(1);
                  setStatusFilter(tab);
                }}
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
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[1020px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Booking ID</th>
                <th className="py-3 px-4">Guest</th>
                <th className="py-3 px-4">Hotel / Property</th>
                <th className="py-3 px-4">Channel</th>
                <th className="py-3 px-4">Stay Dates</th>
                <th className="py-3 px-4">Gross / Net</th>
                <th className="py-3 px-4">Payment</th>
                <th className="py-3 px-4">State</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={9} className="p-0">
                    <TableSkeleton rows={6} cols={9} />
                  </td>
                </tr>
              ) : bookings.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-10 text-center text-sm text-slate-500">
                    No reservations match your filter criteria.
                  </td>
                </tr>
              ) : (
                bookings.map((b) => (
                  <tr key={b.id || b.booking_id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4 font-bold text-[#1D63C6]">
                      <span className="inline-flex items-center gap-1.5">
                        <CalendarCheck className="w-3.5 h-3.5" />#{b.booking_id}
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900">{b.customer_name}</div>
                      <div className="text-[11.5px] text-slate-500">
                        {b.customer_phone || b.customer_email} · {b.room_name}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                        <Building2 className="w-3.5 h-3.5 text-[#1D63C6] shrink-0" />
                        <span>{b.property_name}</span>
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge label={b.channel} variant="purple" />
                    </td>
                    <td className="py-3.5 px-4 text-slate-600">
                      <div>
                        {b.checkin_date} → {b.checkout_date}
                      </div>
                      <div className="text-[11.5px] text-slate-400">
                        {b.num_room_nights} nights · {b.pax} pax
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-bold text-slate-900">
                        ₹{Number(b.amount_after_tax || 0).toLocaleString('en-IN')}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        Net: ₹{Number(b.net_after_tax || 0).toLocaleString('en-IN')} (Comm ₹
                        {Number(b.commission || 0)})
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge
                        label={b.payment_status}
                        variant={PAYMENT_VARIANTS[b.payment_status] || 'gray'}
                      />
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge
                        label={
                          (b.channel || '').toLowerCase() === 'booking engine' &&
                          (b.state === 'new' || b.state === 'pending')
                            ? 'Pending'
                            : b.state
                        }
                        variant={STATE_VARIANTS[b.state] || 'gray'}
                      />
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      {(b.channel || '').toLowerCase() === 'booking engine' ? (
                        <span className="text-[11px] font-medium text-slate-400">Read-only</span>
                      ) : (
                        b.state !== 'cancelled' && (
                          <button
                            type="button"
                            onClick={() => updateState(b.booking_id, 'cancelled')}
                            className="text-xs font-semibold text-red-600 hover:underline cursor-pointer"
                          >
                            Cancel
                          </button>
                        )
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {total > 20 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100 text-xs text-slate-600">
            <span>
              Page {page} of {Math.max(1, Math.ceil(total / 20))} ({total} reservations)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-3 py-1 rounded-md border border-slate-200 disabled:opacity-40 hover:bg-slate-50 cursor-pointer"
              >
                Prev
              </button>
              <button
                type="button"
                disabled={page >= Math.ceil(total / 20)}
                onClick={() => setPage((p) => p + 1)}
                className="px-3 py-1 rounded-md border border-slate-200 disabled:opacity-40 hover:bg-slate-50 cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
