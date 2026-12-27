import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { PageContentSkeleton } from '../components/common/Skeleton';
import {
  ArrowLeft,
  Building2,
  MapPin,
  Phone,
  Mail,
  Globe,
  BedDouble,
  IndianRupee,
} from 'lucide-react';
import { adminApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';

export default function HotelDetailsPage() {
  const { hotelId } = useParams();
  const navigate = useNavigate();

  const [hotel, setHotel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setNotFound(false);
    setError('');

    adminApi
      .getHotelDetails(hotelId)
      .then((data) => {
        if (!cancelled) setHotel(data);
      })
      .catch((err) => {
        if (cancelled) return;
        const msg = err?.message || 'Failed to load hotel details.';
        if (msg.toLowerCase().includes('not found')) {
          setNotFound(true);
        } else {
          setError(msg);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [hotelId]);

  const totalRooms = useMemo(
    () => (hotel?.rooms || []).reduce((sum, r) => sum + (r.total_rooms || 0), 0),
    [hotel]
  );
  const totalAvailable = useMemo(
    () => (hotel?.rooms || []).reduce((sum, r) => sum + (r.available_today || 0), 0),
    [hotel]
  );

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => navigate('/admin/hotels')}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-[13px] font-semibold text-slate-700 shadow-2xs cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4 text-slate-500" />
            <span>Back to Hotels</span>
          </button>

          {hotel && (
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
                  {hotel.name}
                </h1>
                <StatusBadge
                  label={hotel.is_active ? 'Active' : 'Inactive'}
                  variant={hotel.is_active ? 'green' : 'gray'}
                />
              </div>
              <p className="text-[12.5px] text-slate-500 mt-0.5">
                Property #{hotel.hotel_id}
                {hotel.property_code ? ` · ${hotel.property_code}` : ''}
                {hotel.external_hotel_id ? ` · Ext: ${hotel.external_hotel_id}` : ''}
              </p>
            </div>
          )}
        </div>
      </div>

      {loading ? (
        <PageContentSkeleton />
      ) : notFound ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center space-y-3">
          <Building2 className="w-8 h-8 mx-auto text-slate-300" />
          <div className="text-sm font-semibold text-slate-800">Hotel not found</div>
          <p className="text-xs text-slate-500">
            No property record exists for ID #{hotelId}.
          </p>
        </div>
      ) : error ? (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-xs font-medium text-red-700">
          {error}
        </div>
      ) : hotel ? (
        <>
          {/* Property Summary & Contact Details */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
              <h2 className="text-[15px] font-bold text-slate-900">
                Property &amp; Address Information
              </h2>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Category</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {hotel.category || 'Hotel'}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Onboarding Slug</dt>
                  <dd className="mt-0.5 font-mono text-xs text-slate-700">
                    {hotel.slug ? `/property/${hotel.slug}` : '—'}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Location</dt>
                  <dd className="mt-0.5 font-medium text-slate-900 flex items-center gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    <span>
                      {hotel.city}
                      {hotel.settings?.state ? `, ${hotel.settings.state}` : ''} (
                      {hotel.settings?.country_code || 'IN'})
                    </span>
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Pin Code</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {hotel.settings?.pin_code || '—'}
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11.5px] text-slate-500 font-medium">Address</dt>
                  <dd className="mt-0.5 text-slate-800">{hotel.settings?.address || '—'}</dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Currency</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {hotel.settings?.currency || 'INR'}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Timezone</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {hotel.settings?.timezone || 'Asia/Kolkata'}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
              <h2 className="text-[15px] font-bold text-slate-900">
                Contact &amp; Inventory Summary
              </h2>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Phone / Mobile</dt>
                  <dd className="mt-0.5 font-medium text-slate-900 flex items-center gap-1.5">
                    <Phone className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    <span>{hotel.settings?.phone || '—'}</span>
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Email</dt>
                  <dd className="mt-0.5 font-medium text-slate-900 flex items-center gap-1.5">
                    <Mail className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    <span className="truncate">{hotel.settings?.email || '—'}</span>
                  </dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11.5px] text-slate-500 font-medium">Website</dt>
                  <dd className="mt-0.5 font-medium text-[#1D63C6] flex items-center gap-1.5">
                    <Globe className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    <span>{hotel.settings?.website || '—'}</span>
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">Room Categories</dt>
                  <dd className="mt-0.5 font-bold text-slate-900">
                    {(hotel.rooms || []).length}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11.5px] text-slate-500 font-medium">
                    Total Rooms / Open Today
                  </dt>
                  <dd className="mt-0.5 font-bold text-slate-900 flex items-center gap-1.5">
                    <BedDouble className="w-4 h-4 text-[#1D63C6]" />
                    <span>
                      {totalRooms} total · {totalAvailable} open
                    </span>
                  </dd>
                </div>
              </dl>
            </div>
          </div>

          {/* Room Types & Associated Rate Plans */}
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 className="text-[15px] font-bold text-slate-900">
                  Room Types &amp; Rate Plans
                </h2>
                <p className="text-[12px] text-slate-500 mt-0.5">
                  Room categories and tariffs configured for {hotel.name}
                </p>
              </div>
            </div>

            {(hotel.rooms || []).length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No room types configured for this property.
              </div>
            ) : (
              <div className="divide-y divide-slate-200">
                {hotel.rooms.map((rt) => (
                  <div key={rt.id} className="p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span className="px-2.5 py-1 rounded-md bg-[#EBF3FF] text-[#1D63C6] font-mono text-xs font-bold">
                          {rt.code}
                        </span>
                        <h3 className="text-[14px] font-bold text-slate-900">{rt.name}</h3>
                      </div>
                      <StatusBadge
                        label={`${rt.available_today} / ${rt.total_rooms} open today`}
                        variant={rt.available_today > 0 ? 'green' : 'red'}
                      />
                    </div>

                    {(rt.rate_plans || []).length > 0 && (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse min-w-[440px]">
                          <thead>
                            <tr className="border-b border-slate-100 text-[11px] font-semibold text-slate-500 uppercase">
                              <th className="py-2 pr-4">Rate Plan Code</th>
                              <th className="py-2 px-4">Label</th>
                              <th className="py-2 px-4">Meal Plan</th>
                              <th className="py-2 pl-4 text-right">Base Rate</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 text-[12.5px]">
                            {rt.rate_plans.map((rp) => (
                              <tr key={rp.id}>
                                <td className="py-2 pr-4 font-mono text-slate-600">{rp.rate_plan_code || rp.code}</td>
                                <td className="py-2 px-4 font-medium text-slate-800">{rp.label}</td>
                                <td className="py-2 px-4 text-slate-600">{rp.meal_plan || '—'}</td>
                                <td className="py-2 pl-4 text-right font-bold text-[#1D63C6] inline-flex items-center justify-end gap-0.5 w-full">
                                  <IndianRupee className="w-3.5 h-3.5" />
                                  {Number(rp.base_rate || 0).toLocaleString('en-IN')}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
