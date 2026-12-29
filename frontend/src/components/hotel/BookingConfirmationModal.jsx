import { useEffect, useState } from 'react';
import { CheckCircle2, Printer, X } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

export default function BookingConfirmationModal({ booking, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    if (!booking?.id) return undefined;
    setData(null);
    setLoading(true);
    setError('');
    hotelOwnerApi
      .getBookingConfirmation(booking.id)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Failed to load booking confirmation.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [booking?.id]);

  if (!booking) return null;

  const prop = data?.property;
  const propName = prop?.name || 'Not available';
  const propCity = prop?.city || '';
  const total = data ? Number(data.amount_after_tax ?? 0) : null;
  const taxes = data ? Number(data.tax_amount ?? 0) : null;
  const roomAmount = data ? Number(data.room_amount ?? 0) : null;

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4 print:static print:bg-white print:p-0">
      <div className="bg-white rounded-2xl border border-slate-200 max-w-2xl w-full max-h-[92vh] overflow-y-auto shadow-xl print:shadow-none print:border-0 print:max-h-none">
        <div className="flex items-center justify-between px-6 py-3 border-b border-slate-100 print:hidden">
          <span className="text-xs font-semibold text-slate-500">Booking Confirmation</span>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-700 rounded"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 sm:p-8 space-y-6">
          {loading && <div className="text-xs text-slate-500 py-8 text-center">Loading booking confirmation...</div>}
          {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">{error}</div>}
          {!loading && !error && data && (
            <>
              <div className="flex items-center justify-between border-b border-slate-200 pb-4">
                <div className="flex items-center gap-3">
                  {prop?.logo_url ? (
                    <img
                      src={prop.logo_url}
                      alt={propName}
                      className="w-11 h-11 rounded-lg object-cover border border-slate-200"
                    />
                  ) : (
                    <div className="w-11 h-11 rounded-lg bg-[#0E63C6] text-white font-bold flex items-center justify-center text-lg">
                      {propName.charAt(0).toUpperCase()}
                    </div>
                  )}
                  <div>
                    <h2 className="text-base font-bold text-slate-900">{propName}</h2>
                    <p className="text-xs text-slate-500">
                      {propCity ? `${propCity} • ` : ''}
                      {data.booking_through || 'Not available'}
                    </p>
                  </div>
                </div>
                <span className="text-xs font-semibold px-3 py-1 rounded-full bg-blue-50 text-[#0E63C6] border border-blue-200">
                  #{data.booking_id || data.id}
                </span>
              </div>

              <div className="text-center space-y-2 py-2">
                <div className="w-12 h-12 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-7 h-7" />
                </div>
                <h1 className="text-xl font-bold text-slate-900">Booking Confirmed</h1>
                <p className="text-xs text-slate-600">
                  Guest: <span className="font-semibold text-slate-900">{data.guest_name || 'Not available'}</span>
                  {data.customer_email ? ` (${data.customer_email})` : ''}
                </p>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 bg-slate-50 rounded-xl p-4 border border-slate-200 text-xs">
                <div>
                  <span className="text-slate-500 block">Check-in</span>
                  <span className="font-semibold text-slate-900">{data.checkin_date || 'Not available'}</span>
                  <span className="text-[11px] text-slate-500 block">
                    {prop?.checkin_time || 'Not available'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Check-out</span>
                  <span className="font-semibold text-slate-900">{data.checkout_date || 'Not available'}</span>
                  <span className="text-[11px] text-slate-500 block">
                    {prop?.checkout_time || 'Not available'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Guests</span>
                  <span className="font-semibold text-slate-900">
                    {data.num_adults ?? 'Not available'} Adult(s)
                    {data.num_children ? `, ${data.num_children} Child(ren)` : ''}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Duration</span>
                  <span className="font-semibold text-slate-900">
                    {data.nights} Night{data.nights > 1 ? 's' : ''}
                  </span>
                </div>
              </div>

              <div className="border border-slate-200 rounded-xl overflow-hidden">
                <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200">
                  <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider">Reservation Summary</h3>
                </div>
                <div className="p-4 space-y-2.5 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-700">
                      {data.room_type_name || 'Not available'} × {data.num_rooms ?? 1}
                      {data.room_number ? ` (Room ${data.room_number})` : ''}
                    </span>
                    <span className="font-semibold text-slate-900">
                      ₹{roomAmount.toLocaleString('en-IN')}
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <span>Taxes & GST</span>
                    <span>₹{taxes.toLocaleString('en-IN')}</span>
                  </div>
                  <div className="border-t border-slate-200 pt-2.5 flex justify-between items-center text-sm font-bold text-slate-900">
                    <span>
                      Total Amount{' '}
                      <span className="text-xs font-normal text-slate-500">
                        ({data.payment_mode || 'Not available'} • {data.state || 'Not available'})
                      </span>
                    </span>
                    <span>₹{total.toLocaleString('en-IN')}</span>
                  </div>
                </div>
              </div>

              <div className="flex justify-end pt-2 print:hidden">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-2 text-xs font-semibold bg-[#0E63C6] text-white px-4 py-2 rounded-lg hover:bg-[#0B52A5]"
                >
                  <Printer className="w-4 h-4" /> Print Confirmation
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
