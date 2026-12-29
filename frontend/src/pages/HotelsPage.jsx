import { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import { Building2, MapPin, BedDouble, LogIn } from 'lucide-react';
import { adminApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import HotelSubscriptionModal from '../components/admin/HotelSubscriptionModal';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';

export default function HotelsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const debouncedSearch = useDebouncedValue(searchQuery, 250);
  const navigate = useNavigate();
  const { user } = useAuth();
  const [subHotel, setSubHotel] = useState(null);
  const canViewSub = user?.role === 'SUPER_ADMIN' || (user?.permissions || []).includes('subscriptions.view');
  const canManageSub = user?.role === 'SUPER_ADMIN' || (user?.permissions || []).includes('subscriptions.manage');
  const location = useLocation();
  const { enterHotelAccess } = useAuth();

  const [hotels, setHotels] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [enteringHotelId, setEnteringHotelId] = useState(null);
  const [updatingApprovalId, setUpdatingApprovalId] = useState(null);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState(
    location.state?.successMessage || ''
  );

  const loadHotels = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await adminApi.getHotels({
        search: debouncedSearch,
        status: statusFilter,
        page,
        pageSize: 20,
      });
      setHotels(res?.hotels || []);
      setTotal(res?.total || 0);
    } catch (err) {
      setError(err?.message || 'Failed to load properties.');
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, statusFilter, page]);

  useEffect(() => {
    setPage(1);
  }, [debouncedSearch, statusFilter]);

  useEffect(() => {
    loadHotels();
  }, [loadHotels]);

  useEffect(() => {
    if (!successMessage) return;
    const timer = setTimeout(() => setSuccessMessage(''), 4000);
    return () => clearTimeout(timer);
  }, [successMessage]);

  const toggleActive = async (hotel) => {
    try {
      await adminApi.updateHotelStatus(hotel.hotel_id, !hotel.is_active);
      setHotels((prev) =>
        prev.map((h) =>
          h.hotel_id === hotel.hotel_id ? { ...h, is_active: !h.is_active } : h
        )
      );
    } catch (err) {
      setError(err?.message || 'Failed to update property status.');
    }
  };

  const handleApprovalChange = async (hotel, nextStatus) => {
    setError('');
    setUpdatingApprovalId(hotel.hotel_id);
    try {
      const updated = await adminApi.updateHotelApproval(hotel.hotel_id, nextStatus);
      setHotels((prev) =>
        prev.map((h) =>
          h.hotel_id === hotel.hotel_id
            ? {
                ...h,
                approval_status: updated?.approval_status || nextStatus,
                is_active: Boolean(updated?.is_active),
              }
            : h
        )
      );
      setSuccessMessage(`Property "${hotel.name}" marked as ${nextStatus}.`);
    } catch (err) {
      setError(err?.message || 'Failed to update approval status.');
    } finally {
      setUpdatingApprovalId(null);
    }
  };

  const handleHotelLogin = async (hotel) => {
    setError('');
    setEnteringHotelId(hotel.hotel_id);
    try {
      await enterHotelAccess(hotel.hotel_id);
      navigate('/property/dashboard');
    } catch (err) {
      setError(err?.message || 'Failed to open Hotel Admin dashboard.');
    } finally {
      setEnteringHotelId(null);
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Hotels &amp; Properties
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {total} registered property record(s) from the live database
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {['all', 'active', 'inactive'].map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => {
                setPage(1);
                setStatusFilter(tab);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize cursor-pointer ${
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

      {successMessage && (
        <div className="rounded-lg bg-[#E6F7EE] border border-[#C6F0D8] px-4 py-2.5 text-xs font-semibold text-[#15803D]">
          {successMessage}
        </div>
      )}

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[780px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Property</th>
                <th className="py-3 px-4">Location</th>
                <th className="py-3 px-4">Room Categories</th>
                <th className="py-3 px-4">Total Units</th>
                <th className="py-3 px-4">Currency / TZ</th>
                <th className="py-3 px-4">is_subscription</th>
                <th className="py-3 px-4">Login</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-0">
                    <TableSkeleton rows={6} cols={7} />
                  </td>
                </tr>
              ) : hotels.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-sm text-slate-500">
                    <Building2 className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No properties match your filter.
                  </td>
                </tr>
              ) : (
                hotels.map((hotel) => {
                  const totalUnits = (hotel.rooms || []).reduce(
                    (sum, r) => sum + (r.total_rooms || 0),
                    0
                  );
                  return (
                    <tr
                      key={hotel.hotel_id}
                      onClick={() => navigate(`/admin/hotels/${hotel.hotel_id}`)}
                      className="hover:bg-slate-50/90 transition-colors cursor-pointer"
                    >
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-lg bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center shrink-0">
                            {hotel.user_initial || hotel.name.charAt(0)}
                          </div>
                          <div>
                            <div className="font-semibold text-[#1D63C6] hover:underline">
                              {hotel.name}
                            </div>
                            <div className="text-[11.5px] text-slate-500 flex flex-wrap items-center gap-1.5">
                              <span>{hotel.category || 'Hotel'}</span>
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  toggleActive(hotel);
                                }}
                                className="cursor-pointer"
                                title="Click to toggle active status"
                              >
                                <StatusBadge
                                  label={hotel.is_active ? 'Active' : 'Inactive'}
                                  variant={hotel.is_active ? 'green' : 'gray'}
                                />
                              </button>
                              {hotel.approval_status && hotel.approval_status !== 'approved' && (
                                <StatusBadge
                                  label={hotel.approval_status === 'rejected' ? 'Rejected' : 'Pending'}
                                  variant={hotel.approval_status === 'rejected' ? 'red' : 'amber'}
                                />
                              )}
                              {hotel.approval_status !== 'approved' && (
                                <button
                                  type="button"
                                  disabled={updatingApprovalId === hotel.hotel_id}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleApprovalChange(hotel, 'approved');
                                  }}
                                  className="px-2 py-0.5 rounded bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-[11px] font-semibold cursor-pointer"
                                >
                                  Approve
                                </button>
                              )}
                              {hotel.approval_status !== 'rejected' && (
                                <button
                                  type="button"
                                  disabled={updatingApprovalId === hotel.hotel_id}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleApprovalChange(hotel, 'rejected');
                                  }}
                                  className="px-2 py-0.5 rounded bg-red-600 hover:bg-red-700 disabled:opacity-60 text-white text-[11px] font-semibold cursor-pointer"
                                >
                                  Reject
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">
                        <span className="inline-flex items-center gap-1.5">
                          <MapPin className="w-3.5 h-3.5 text-slate-400" />
                          {hotel.city}
                          {hotel.settings?.state ? `, ${hotel.settings.state}` : ''}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-slate-700">
                        {(hotel.rooms || []).length} categories
                      </td>
                      <td className="py-3.5 px-4 font-semibold text-slate-900">
                        <span className="inline-flex items-center gap-1.5">
                          <BedDouble className="w-3.5 h-3.5 text-slate-400" />
                          {totalUnits}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-xs text-slate-600">
                        {hotel.settings?.currency || 'INR'} ·{' '}
                        {hotel.settings?.timezone || 'Asia/Kolkata'}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {canViewSub && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSubHotel({ id: hotel.hotel_id, name: hotel.name });
                              }}
                              className="px-2 py-0.5 rounded bg-blue-50 hover:bg-blue-100 text-[#0E63C6] border border-blue-200 text-[11px] font-semibold cursor-pointer"
                            >
                              Subscription
                            </button>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <button
                          type="button"
                          disabled={enteringHotelId === hotel.hotel_id}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleHotelLogin(hotel);
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-xs font-semibold shadow-2xs transition-colors cursor-pointer"
                          title={`Login to ${hotel.name} Hotel Admin Dashboard`}
                        >
                          <LogIn className="w-3.5 h-3.5" />
                          <span>{enteringHotelId === hotel.hotel_id ? 'Opening...' : 'Login'}</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        {total > 20 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100 text-xs text-slate-600">
            <span>
              Page {page} of {Math.max(1, Math.ceil(total / 20))} ({total} properties)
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
      {subHotel && (
        <HotelSubscriptionModal
          hotel={subHotel}
          canManage={canManageSub}
          onClose={() => setSubHotel(null)}
        />
      )}
    </div>
  );
}
