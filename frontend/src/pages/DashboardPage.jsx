import { useEffect, useState } from 'react';
import { adminApi } from '../services/api';
import { DashboardSkeleton } from '../components/common/Skeleton';
import StatusBadge from '../components/common/StatusBadge';
import KpiCard from '../components/dashboard/KpiCard';
import OccupancyDonutCard from '../components/dashboard/OccupancyDonutCard';
import WeeklyTrendCard from '../components/dashboard/WeeklyTrendCard';
import RoomDistributionCard from '../components/dashboard/RoomDistributionCard';
import RecentActivitiesCard from '../components/dashboard/RecentActivitiesCard';

export default function DashboardPage() {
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
  const summary = dashboard?.summary || {};
  const primaryKpis = [
    {
      id: 'total-hotels',
      label: 'Total Hotels',
      value: String(summary.total_properties ?? 0),
      subtitle: `${summary.active_properties ?? 0} active propert${(summary.active_properties ?? 0) === 1 ? 'y' : 'ies'}`,
      variant: 'blue',
    },
    {
      id: 'total-rooms',
      label: 'Total Rooms',
      value: String(summary.total_rooms ?? dashboard?.occupancyOverview?.totalUnits ?? 0),
      subtitle: `${summary.room_categories ?? 0} categories · ${summary.available_today ?? 0} available today`,
      variant: 'default',
    },
    {
      id: 'total-users',
      label: 'Total Users',
      value: String(summary.total_users ?? 0),
      subtitle: `${summary.core_users ?? 0} core · ${summary.platform_sub_users ?? 0} system · ${summary.hotel_sub_users ?? 0} hotel staff`,
      variant: 'indigo',
    },
    {
      id: 'total-revenue',
      label: 'Total Revenue',
      value: `₹${Number(summary.total_revenue || 0).toLocaleString('en-IN')}`,
      subtitle: `${summary.total_bookings ?? 0} non-cancelled & recorded booking(s)`,
      variant: 'emerald',
    },
  ];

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
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <DashboardSkeleton />
      ) : dashboard ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            {primaryKpis.map((kpi) => (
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

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-white rounded-xl border border-slate-200 p-5">
              <h2 className="text-[15px] font-bold text-slate-900 mb-3">
                Recent Booking Activity
              </h2>
              {(dashboard.recentBookings || []).length === 0 ? (
                <p className="text-xs text-slate-500">No recent bookings recorded.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 uppercase">
                      <tr>
                        <th className="py-2 pr-2">Booking</th>
                        <th className="py-2 px-2">Property</th>
                        <th className="py-2 px-2">Amount</th>
                        <th className="py-2 pl-2">State</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {dashboard.recentBookings.map((b) => (
                        <tr key={b.id}>
                          <td className="py-2 pr-2 font-mono">{b.booking_id}</td>
                          <td className="py-2 px-2 text-slate-700">{b.property_name}</td>
                          <td className="py-2 px-2 font-semibold">
                            ₹{Number(b.amount_after_tax || 0).toLocaleString('en-IN')}
                          </td>
                          <td className="py-2 pl-2">
                            <StatusBadge
                              label={b.state}
                              variant={b.state === 'cancelled' ? 'red' : 'green'}
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5">
              <h2 className="text-[15px] font-bold text-slate-900 mb-3">
                Property-Wise Performance
              </h2>
              {(dashboard.propertyPerformance || []).length === 0 ? (
                <p className="text-xs text-slate-500">No properties available.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 uppercase">
                      <tr>
                        <th className="py-2 pr-2">Property</th>
                        <th className="py-2 px-2">Rooms</th>
                        <th className="py-2 px-2">Occ %</th>
                        <th className="py-2 pl-2 text-right">Revenue</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {dashboard.propertyPerformance.map((p) => (
                        <tr key={p.property_id}>
                          <td className="py-2 pr-2 font-semibold text-slate-800">{p.name}</td>
                          <td className="py-2 px-2 text-slate-600">
                            {p.available_today}/{p.total_rooms}
                          </td>
                          <td className="py-2 px-2 text-slate-600">{p.occupancy_pct}%</td>
                          <td className="py-2 pl-2 text-right font-semibold text-slate-900">
                            ₹{Number(p.revenue || 0).toLocaleString('en-IN')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
