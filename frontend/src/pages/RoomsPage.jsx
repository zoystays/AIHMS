import { useEffect, useState } from 'react';
import { useOutletContext, useSearchParams } from 'react-router-dom';
import { BedDouble, IndianRupee } from 'lucide-react';
import { adminApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';
import { CardsSkeleton } from '../components/common/Skeleton';
import { useDebouncedValue } from '../hooks/useDebouncedValue';

export default function RoomsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const debouncedSearch = useDebouncedValue(searchQuery, 250);
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get('tab') === 'rates' ? 'rates' : 'inventory';
  const [roomTypes, setRoomTypes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    adminApi
      .getRoomTypes({ search: debouncedSearch, page: 1, pageSize: 50 })
      .then((res) => {
        if (!cancelled) setRoomTypes(res?.room_types || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Failed to load rooms and rate plans.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [debouncedSearch]);

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Rooms &amp; Rate Plans
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Live room categories, inventory counts, and rate plans across all properties
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSearchParams({})}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              activeTab === 'inventory'
                ? 'bg-[#0E63C6] text-white'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            <BedDouble className="w-3.5 h-3.5" />
            Room Inventory
          </button>
          <button
            type="button"
            onClick={() => setSearchParams({ tab: 'rates' })}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              activeTab === 'rates'
                ? 'bg-[#0E63C6] text-white'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            <IndianRupee className="w-3.5 h-3.5" />
            Rate Plans
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <CardsSkeleton count={4} />
      ) : roomTypes.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          No room types found.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {roomTypes.map((rt) => (
            <div
              key={rt.id}
              className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-[#EBF3FF] text-[#1D63C6] font-bold text-xs flex items-center justify-center">
                    {rt.code}
                  </div>
                  <div>
                    <h3 className="text-[15px] font-bold text-slate-900">{rt.name}</h3>
                    <p className="text-[12px] text-slate-500">{rt.property_name}</p>
                  </div>
                </div>

                <StatusBadge
                  label={`${rt.available_today} / ${rt.total_rooms} open today`}
                  variant={rt.available_today > 3 ? 'green' : 'orange'}
                />
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse min-w-[460px]">
                  <thead>
                    <tr className="border-b border-slate-100 text-[11.5px] font-semibold text-slate-500 uppercase">
                      <th className="py-2 pr-4">Rate Plan Code</th>
                      <th className="py-2 px-4">Label</th>
                      <th className="py-2 pl-4 text-right">Base Rate (INR)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-[13px]">
                    {(rt.rate_plans || []).map((rp) => (
                      <tr key={rp.id} className="hover:bg-slate-50/70">
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                          {rp.rate_plan_code || rp.code}
                        </td>
                        <td className="py-2.5 px-4 font-semibold text-slate-900">{rp.label}</td>
                        <td className="py-2.5 pl-4 text-right font-bold text-[#1D63C6]">
                          ₹{Number(rp.base_rate || 0).toLocaleString('en-IN')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
