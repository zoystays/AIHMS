import { useEffect, useState } from 'react';
import { BedDouble, IndianRupee } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { adminApi } from '../services/api';
import KpiCard from '../components/dashboard/KpiCard';
import OccupancyDonutCard from '../components/dashboard/OccupancyDonutCard';
import WeeklyTrendCard from '../components/dashboard/WeeklyTrendCard';
import RoomDistributionCard from '../components/dashboard/RoomDistributionCard';
import RecentActivitiesCard from '../components/dashboard/RecentActivitiesCard';

export default function DashboardPage() {
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState(null);
  const [hotels, setHotels] = useState([]);
  const [selectedPropertyId, setSelectedPropertyId] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    adminApi
      .getHotels({ page: 1, pageSize: 100 })
      .then((res) => setHotels(res?.hotels || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    adminApi
      .getDashboard(selectedPropertyId || undefined)
      .then((data) => {
        if (!cancelled) setDashboard(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Failed to load dashboard data.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedPropertyId]);

  const activeProp = hotels.find((h) => String(h.hotel_id) === String(selectedPropertyId));

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight leading-tight">
            Dashboard
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {activeProp
              ? `Property overview for ${activeProp.name}, ${activeProp.city}`
              : 'Real-time multi-property overview across AIHMS'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {hotels.length > 0 && (
            <select
              value={selectedPropertyId}
              onChange={(e) => setSelectedPropertyId(e.target.value)}
              aria-label="Filter dashboard by property"
              className="px-3 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#0E63C6] cursor-pointer"
            >
              <option value="">All Properties ({hotels.length})</option>
              {hotels.map((h) => (
                <option key={h.hotel_id} value={h.hotel_id}>
                  {h.name} ({h.city})
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() =>
              navigate(
                selectedPropertyId
                  ? `/admin/update-rooms?property_id=${encodeURIComponent(selectedPropertyId)}`
                  : '/admin/update-rooms'
              )
            }
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-[13px] font-semibold text-slate-700 shadow-2xs transition-colors cursor-pointer"
          >
            <BedDouble className="w-4 h-4 text-slate-500" />
            <span>Update Rooms</span>
          </button>

          <button
            type="button"
            onClick={() =>
              navigate(
                selectedPropertyId
                  ? `/admin/update-rates?property_id=${encodeURIComponent(selectedPropertyId)}`
                  : '/admin/update-rates'
              )
            }
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] text-[13px] font-semibold text-white shadow-xs transition-colors cursor-pointer"
          >
            <IndianRupee className="w-4 h-4" />
            <span>Update Rates</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
          Loading real-time dashboard metrics...
        </div>
      ) : dashboard ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            {dashboard.kpis.map((kpi) => (
              <KpiCard key={kpi.id} {...kpi} />
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <OccupancyDonutCard data={dashboard.occupancyOverview} />
            <WeeklyTrendCard data={dashboard.weeklyTrend} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <RoomDistributionCard items={dashboard.roomDistribution} />
            <RecentActivitiesCard activities={dashboard.recentActivities} />
          </div>
        </>
      ) : null}
    </div>
  );
}
