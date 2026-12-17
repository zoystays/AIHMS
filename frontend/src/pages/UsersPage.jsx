import { useCallback, useEffect, useMemo, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { ShieldCheck, CheckCircle2 } from 'lucide-react';
import { adminApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';
import { useDebouncedValue } from '../hooks/useDebouncedValue';

const ALL_PERMISSIONS = [
  { key: 'update_rates', label: 'Update Rates' },
  { key: 'update_rooms', label: 'Update Rooms' },
  { key: 'bulk_update', label: 'Bulk Update' },
  { key: 'live_bookings', label: 'Live Bookings' },
  { key: 'settings', label: 'Settings' },
];

export default function UsersPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const debouncedSearch = useDebouncedValue(searchQuery, 200);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const rows = await adminApi.getUsers();
      setUsers(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err?.message || 'Failed to load users.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const filtered = useMemo(() => {
    const q = debouncedSearch.toLowerCase();
    return users.filter((u) => {
      const matchesSearch =
        (u.full_name || '').toLowerCase().includes(q) ||
        (u.email || '').toLowerCase().includes(q) ||
        (u.username || '').toLowerCase().includes(q) ||
        (u.role || '').toLowerCase().includes(q);
      const matchesRole = roleFilter === 'all' || u.role === roleFilter;
      return matchesSearch && matchesRole;
    });
  }, [users, debouncedSearch, roleFilter]);

  const toggleStatus = async (u) => {
    const nextStatus = u.account_status === 'active' ? 'pending' : 'active';
    setError('');
    try {
      const updated = await adminApi.updateUser(u.id, { account_status: nextStatus });
      setUsers((prev) => prev.map((row) => (row.id === u.id ? updated : row)));
    } catch (err) {
      setError(err?.message || 'Failed to update user status.');
    }
  };

  const togglePermission = async (u, permKey) => {
    const has = (u.permissions || []).includes(permKey);
    const nextPerms = has
      ? u.permissions.filter((p) => p !== permKey)
      : [...(u.permissions || []), permKey];
    setError('');
    try {
      const updated = await adminApi.updateUser(u.id, { permissions: nextPerms });
      setUsers((prev) => prev.map((row) => (row.id === u.id ? updated : row)));
    } catch (err) {
      setError(err?.message || 'Failed to update permissions.');
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Users &amp; RBAC Permissions
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Manage account status and module permissions persisted in MySQL
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {['all', 'SUPER_ADMIN', 'ADMIN', 'HOTEL_OWNER', 'HOTEL_ADMIN_USER', 'HOTEL_USER'].map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setRoleFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                roleFilter === tab
                  ? 'bg-[#0E63C6] text-white'
                  : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[860px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">User</th>
                <th className="py-3 px-4">Property &amp; Role</th>
                <th className="py-3 px-4">Module Permissions</th>
                <th className="py-3 px-4">Account Status</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="p-0">
                    <TableSkeleton rows={5} cols={5} />
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-10 text-center text-sm text-slate-500">
                    No users match your filter.
                  </td>
                </tr>
              ) : (
                filtered.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-full bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center shrink-0">
                          {(u.full_name || 'U').charAt(0).toUpperCase()}
                        </div>
                        <div>
                          <div className="font-semibold text-slate-900">{u.full_name}</div>
                          <div className="text-[11.5px] text-slate-500">
                            @{u.username} · {u.email}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-medium text-slate-800">
                        {u.property_id ? `Property #${u.property_id}` : 'All Properties'}
                      </div>
                      <div className="inline-flex items-center gap-1 text-[11.5px] text-[#1D63C6] font-semibold uppercase">
                        <ShieldCheck className="w-3 h-3" />
                        {u.role}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="flex flex-wrap gap-1.5">
                        {ALL_PERMISSIONS.map((p) => {
                          const active = (u.permissions || []).includes(p.key);
                          return (
                            <button
                              key={p.key}
                              type="button"
                              disabled={u.role === 'SUPER_ADMIN' || u.role === 'super_admin'}
                              onClick={() => togglePermission(u, p.key)}
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold border transition-colors ${
                                u.role === 'SUPER_ADMIN' || u.role === 'super_admin'
                                  ? 'cursor-default'
                                  : 'cursor-pointer'
                              } ${
                                active
                                  ? 'bg-[#EBF3FF] border-[#BFDBFE] text-[#1D63C6]'
                                  : 'bg-slate-50 border-slate-200 text-slate-400'
                              }`}
                            >
                              {p.label}
                            </button>
                          );
                        })}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge
                        label={u.account_status}
                        variant={u.account_status === 'active' ? 'green' : 'orange'}
                      />
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      {u.role !== 'SUPER_ADMIN' && u.role !== 'super_admin' && (
                        <button
                          type="button"
                          onClick={() => toggleStatus(u)}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-[#0E63C6] hover:underline cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          {u.account_status === 'active' ? 'Set Pending' : 'Approve'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
