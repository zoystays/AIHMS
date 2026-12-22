import { useCallback, useEffect, useState } from 'react';
import { UserPlus } from 'lucide-react';
import { platformManagementApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';

export default function PlatformSubUsersPage() {
  const [subUsers, setSubUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [creatingUser, setCreatingUser] = useState(false);
  const [updatingUserId, setUpdatingUserId] = useState(null);

  const [userForm, setUserForm] = useState({
    full_name: '',
    username: '',
    email: '',
    phone_number: '',
    password: '',
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const userRes = await platformManagementApi.getSubUsers();
      setSubUsers(userRes?.sub_users || []);
    } catch (err) {
      setError(err?.message || 'Failed to load System Users.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateSubUser = async (e) => {
    e.preventDefault();
    if (creatingUser) return;
    setError('');
    setNotice('');
    setCreatingUser(true);
    try {
      const res = await platformManagementApi.createSubUser(userForm);
      setSubUsers((prev) => [res.sub_user, ...prev]);
      setUserForm({
        full_name: '',
        username: '',
        email: '',
        phone_number: '',
        password: '',
      });
      setNotice(
        `System User "${res.sub_user.full_name}" created with status "pending". Activate when ready.`
      );
    } catch (err) {
      setError(err?.message || 'Failed to create System User.');
    } finally {
      setCreatingUser(false);
    }
  };

  const handleStatusChange = async (u, nextStatus) => {
    if (updatingUserId !== null) return;
    setError('');
    setNotice('');
    setUpdatingUserId(u.id);
    try {
      const res = await platformManagementApi.updateSubUser(u.id, { account_status: nextStatus });
      setSubUsers((prev) => prev.map((row) => (row.id === u.id ? res.sub_user : row)));
      setNotice(
        `System User "${u.full_name}" is now ${res.sub_user?.account_status || nextStatus}.`
      );
    } catch (err) {
      setError(err?.message || 'Failed to update status.');
    } finally {
      setUpdatingUserId(null);
    }
  };

  return (
    <div className="space-y-6 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">System Users</h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          Create and manage System Users with Super Admin portal access. Login URL: <code>/login</code>
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs font-medium text-emerald-700">
          {notice}
        </div>
      )}

      {/* Create System User */}
      <form
        onSubmit={handleCreateSubUser}
        className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 max-w-2xl"
      >
        <div className="flex items-center gap-2">
          <UserPlus className="w-4 h-4 text-[#0E63C6]" />
          <h2 className="text-sm font-bold text-slate-900">Add System User</h2>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <input
            type="text"
            required
            value={userForm.full_name}
            onChange={(e) => setUserForm((p) => ({ ...p, full_name: e.target.value }))}
            placeholder="Full Name"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            required
            value={userForm.username}
            onChange={(e) => setUserForm((p) => ({ ...p, username: e.target.value }))}
            placeholder="Username"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="email"
            required
            value={userForm.email}
            onChange={(e) => setUserForm((p) => ({ ...p, email: e.target.value }))}
            placeholder="Email"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="password"
            required
            value={userForm.password}
            onChange={(e) => setUserForm((p) => ({ ...p, password: e.target.value }))}
            placeholder="Strong Password"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
        </div>
        <button
          type="submit"
          disabled={creatingUser}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold cursor-pointer"
        >
          <UserPlus className="w-3.5 h-3.5" />
          {creatingUser ? 'Creating...' : 'Create System User (Pending Activation)'}
        </button>
      </form>

      {/* System Users List */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={5} cols={3} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px] min-w-[600px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-3 px-4">Employee</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {subUsers.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="py-8 text-center text-xs text-slate-500">
                      No System Users created yet.
                    </td>
                  </tr>
                ) : (
                  subUsers.map((u) => (
                    <tr key={u.id}>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-900">{u.full_name}</div>
                        <div className="text-xs text-slate-500">
                          {u.username} · {u.email}
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge
                          label={u.account_status}
                          variant={u.account_status === 'active' ? 'green' : 'orange'}
                        />
                      </td>
                      <td className="py-3 px-4 text-right space-x-2">
                        {u.account_status !== 'active' ? (
                          <button
                            type="button"
                            disabled={updatingUserId === u.id}
                            onClick={() => handleStatusChange(u, 'active')}
                            className="px-2.5 py-1 rounded bg-emerald-600 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold cursor-pointer"
                          >
                            {updatingUserId === u.id ? 'Processing...' : 'Activate'}
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={updatingUserId === u.id}
                            onClick={() => handleStatusChange(u, 'inactive')}
                            className="px-2.5 py-1 rounded bg-slate-200 disabled:opacity-50 disabled:cursor-not-allowed text-slate-700 text-xs font-semibold cursor-pointer"
                          >
                            {updatingUserId === u.id ? 'Processing...' : 'Deactivate'}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
