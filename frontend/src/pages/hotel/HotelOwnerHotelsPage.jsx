import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Building2, MapPin, Plus, ArrowRight, RefreshCw, BedDouble } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import StatusBadge from '../../components/common/StatusBadge';
import { TableSkeleton } from '../../components/common/Skeleton';

const APPROVAL_BADGE = {
  approved: { label: 'Approved', variant: 'green' },
  pending: { label: 'Pending Approval', variant: 'amber' },
  rejected: { label: 'Rejected', variant: 'red' },
};

export default function HotelOwnerHotelsPage() {
  const navigate = useNavigate();
  const { selectedPropertyId, selectOwnerProperty } = useAuth();
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadProperties = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await hotelOwnerApi.getOwnedProperties();
      setProperties(res?.properties || []);
    } catch (err) {
      setError(err?.message || 'Failed to load your hotels.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    hotelOwnerApi.clearAddHotelEntry().catch(() => {});
    loadProperties();
  }, [loadProperties]);

  const handleOpenDashboard = (prop) => {
    if (prop.approval_status !== 'approved') return;
    selectOwnerProperty(prop.property_id);
    navigate('/property/dashboard');
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">My Hotels</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Manage all properties registered under your Hotel Owner account
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadProperties}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={async () => {
              try {
                await hotelOwnerApi.authorizeAddHotelEntry();
                navigate('/property/onboard');
              } catch (err) {
                setError(err?.message || 'Unable to authorize Add Hotel onboarding.');
              }
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] text-white text-xs font-semibold shadow-sm transition-colors cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>Add Hotel</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[700px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Hotel</th>
                <th className="py-3 px-4">Location</th>
                <th className="py-3 px-4">Rooms</th>
                <th className="py-3 px-4">Approval Status</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="p-0">
                    <TableSkeleton rows={4} cols={5} />
                  </td>
                </tr>
              ) : properties.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-10 text-center text-sm text-slate-500">
                    <Building2 className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No properties found for your account yet. Click &ldquo;Add New Hotel&rdquo; to register one.
                  </td>
                </tr>
              ) : (
                properties.map((prop) => {
                  const statusMeta =
                    APPROVAL_BADGE[prop.approval_status] || APPROVAL_BADGE.pending;
                  const isApproved = prop.approval_status === 'approved';
                  const isCurrent = isApproved && selectedPropertyId === prop.property_id;
                  return (
                    <tr key={prop.property_id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-lg bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center shrink-0">
                            {(prop.property_name || 'H').charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <div className="font-semibold text-slate-900 flex items-center gap-2">
                              <span>{prop.property_name}</span>
                              {isCurrent && (
                                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-[#EBF3FF] text-[#0E63C6]">
                                  Active
                                </span>
                              )}
                            </div>
                            <div className="text-[11.5px] text-slate-500">
                              {prop.category || 'Hotel'} · Property #{prop.property_id}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">
                        <span className="inline-flex items-center gap-1.5">
                          <MapPin className="w-3.5 h-3.5 text-slate-400" />
                          {prop.city || '—'}
                          {prop.state ? `, ${prop.state}` : ''}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 font-semibold text-slate-800">
                        <span className="inline-flex items-center gap-1.5">
                          <BedDouble className="w-3.5 h-3.5 text-slate-400" />
                          {prop.total_rooms ?? 0}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <StatusBadge label={statusMeta.label} variant={statusMeta.variant} />
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        {isApproved ? (
                          <button
                            type="button"
                            onClick={() => handleOpenDashboard(prop)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] text-white text-xs font-semibold shadow-2xs transition-colors cursor-pointer"
                          >
                            <span>Open Dashboard</span>
                            <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400 font-medium">
                            {prop.approval_status === 'rejected'
                              ? 'Dashboard unavailable (Rejected)'
                              : 'Awaiting Super Admin approval'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
