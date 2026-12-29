import { useCallback, useEffect, useMemo, useState } from 'react';
import { Eye, KeyRound, Search, ShieldCheck, Trash2, UserPlus, X } from 'lucide-react';
import { platformManagementApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';

const PLATFORM_PERMISSION_MODULES = [
  {
    module: 'Dashboard & Hotels',
    items: [
      { label: 'Dashboard', code: 'dashboard.view' },
      { label: 'Hotels List', code: 'hotels.view' },
      { label: 'Create Hotels', code: 'hotels.create' },
      { label: 'Edit Hotels', code: 'hotels.edit' },
      { label: 'Toggle Hotel Status', code: 'hotels.status' },
      { label: 'Hotel Approval', code: 'hotels.approve' },
      { label: 'Hotel Access Mode', code: 'hotels.access' },
      { label: 'View Subscriptions', code: 'subscriptions.view' },
      { label: 'Manage Subscriptions', code: 'subscriptions.manage' },
    ],
  },
  {
    module: 'Bookings, Rooms & Master',
    items: [
      { label: 'Live Bookings', code: 'bookings.view' },
      { label: 'View Reservations', code: 'reservations.view' },
      { label: 'Update Reservations', code: 'reservations.edit' },
      { label: 'Rooms & Rates', code: 'rooms.view' },
      { label: 'Edit Rooms & Rates', code: 'rooms.edit' },
      { label: 'Booking Engine', code: 'booking_engine.view' },
      { label: 'Edit Booking Engine', code: 'booking_engine.edit' },
      { label: 'Master Rate Plans', code: 'master.rate_plans.view' },
    ],
  },
  {
    module: 'Administration',
    items: [
      { label: 'View Users', code: 'users.view' },
      { label: 'System Users', code: 'sub_users.manage' },
      { label: 'Logs', code: 'logs.view' },
      { label: 'View Settings', code: 'settings.view' },
      { label: 'Edit Settings', code: 'settings.edit' },
      { label: 'Settings', code: 'settings.manage' },
    ],
  },
];

export default function PlatformSubUsersPage() {
  const [subUsers, setSubUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [createdPasswordBanner, setCreatedPasswordBanner] = useState(null);
  const [search, setSearch] = useState('');

  const [creatingUser, setCreatingUser] = useState(false);
  const [updatingUserId, setUpdatingUserId] = useState(null);
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    phone_number: '',
    designation: '',
    username: '',
    password: '',
  });

  const [privilegeUser, setPrivilegeUser] = useState(null);
  const [selectedPermCodes, setSelectedPermCodes] = useState([]);
  const [savingPrivileges, setSavingPrivileges] = useState(false);
  const [viewUser, setViewUser] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [page, setPage] = useState(1);
  const PAGE_SIZE = 8;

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

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return subUsers;
    return subUsers.filter(
      (u) =>
        (u.full_name || u.name || '').toLowerCase().includes(q) ||
        (u.username || '').toLowerCase().includes(q) ||
        (u.email || '').toLowerCase().includes(q) ||
        (u.phone_number || '').toLowerCase().includes(q) ||
        (u.designation || '').toLowerCase().includes(q)
    );
  }, [subUsers, search]);

  const totalPages = Math.max(1, Math.ceil(filteredUsers.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedUsers = filteredUsers.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    if (creatingUser) return;
    setError('');
    setNotice('');
    setCreatedPasswordBanner(null);

    if (!form.full_name.trim() || !form.email.trim() || !form.username.trim() || !form.password) {
      setError('Name, Email ID, User Name, and Password are required.');
      return;
    }

    setCreatingUser(true);
    try {
      await platformManagementApi.createSubUser({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone_number: form.phone_number.trim(),
        designation: form.designation.trim(),
        username: form.username.trim(),
        password: form.password,
      });
      setCreatedPasswordBanner({
        username: form.username.trim(),
        password: form.password,
      });
      setForm({
        full_name: '',
        email: '',
        phone_number: '',
        designation: '',
        username: '',
        password: '',
      });
      setNotice('System User created with ADMIN role.');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to create System User.');
    } finally {
      setCreatingUser(false);
    }
  };

  const handleToggleStatus = async (u) => {
    if (updatingUserId) return;
    setUpdatingUserId(u.id);
    setError('');
    setNotice('');
    try {
      const nextStatus = (u.account_status || u.status || '').toLowerCase() === 'active' ? 'inactive' : 'active';
      await platformManagementApi.updateSubUser(u.id, { account_status: nextStatus });
      setNotice(`Updated ${u.full_name || u.name} status to ${nextStatus}.`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to update user status.');
    } finally {
      setUpdatingUserId(null);
    }
  };

  const openPrivilegeModal = (u) => {
    setSelectedPermCodes([...(u.effective_permissions || u.grants || [])]);
    setPrivilegeUser(u);
    setError('');
    setNotice('');
  };

  const toggleModuleAll = (items) => {
    const codes = items.map((i) => i.code);
    const allSelected = codes.every((c) => selectedPermCodes.includes(c));
    if (allSelected) {
      setSelectedPermCodes((prev) => prev.filter((c) => !codes.includes(c)));
    } else {
      setSelectedPermCodes((prev) => Array.from(new Set([...prev, ...codes])));
    }
  };

  const toggleSinglePerm = (code) => {
    setSelectedPermCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleSavePrivileges = async () => {
    if (!privilegeUser || savingPrivileges) return;
    setSavingPrivileges(true);
    setError('');
    setNotice('');
    try {
      await platformManagementApi.updateSubUser(privilegeUser.id, {
        grants: selectedPermCodes,
      });
      setPrivilegeUser(null);
      setNotice(`Saved privileges for ${privilegeUser.full_name || privilegeUser.name}.`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to save privileges.');
    } finally {
      setSavingPrivileges(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || updatingUserId) return;
    setUpdatingUserId(deleteTarget.id);
    setError('');
    setNotice('');
    try {
      await platformManagementApi.deleteSubUser?.(deleteTarget.id);
      setNotice(`Deleted user ${deleteTarget.full_name || deleteTarget.name}.`);
      setDeleteTarget(null);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to delete user.');
    } finally {
      setUpdatingUserId(null);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">System Users</h1>
        <p className="text-xs text-gray-500 mt-0.5">
          Create and manage platform-level ADMIN accounts and their privileges.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 text-sm">
          {error}
        </div>
      )}
      {notice && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2.5 text-sm">
          {notice}
        </div>
      )}
      {createdPasswordBanner && (
        <div className="bg-blue-50 border border-blue-200 text-blue-900 px-4 py-3 text-xs flex items-center justify-between gap-3">
          <div>
            User <strong>{createdPasswordBanner.username}</strong> created. Initial password:{' '}
            <code className="px-1.5 py-0.5 bg-white border border-blue-200 font-mono">
              {createdPasswordBanner.password}
            </code>
          </div>
          <button
            type="button"
            onClick={() => setCreatedPasswordBanner(null)}
            className="text-blue-700 hover:text-blue-900 font-semibold"
          >
            Dismiss
          </button>
        </div>
      )}

      <form
        onSubmit={handleCreateUser}
        className="bg-white border border-gray-200 p-5 shadow-sm space-y-4"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-gray-900">
          <UserPlus className="w-4 h-4 text-blue-600" />
          <span>Create User (ADMIN)</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Name *</label>
            <input
              type="text"
              required
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              placeholder="Full Name"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Email ID *</label>
            <input
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="admin@company.com"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Mobile</label>
            <input
              type="text"
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              placeholder="Mobile Number"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Designation</label>
            <input
              type="text"
              value={form.designation}
              onChange={(e) => setForm({ ...form, designation: e.target.value })}
              placeholder="e.g. Operations Admin"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">User Name *</label>
            <input
              type="text"
              required
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              placeholder="Username"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Password *</label>
            <input
              type="password"
              required
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Password"
              className="w-full px-3 py-2 border border-gray-300 text-sm"
            />
          </div>
        </div>
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={creatingUser}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50"
          >
            <UserPlus className="w-3.5 h-3.5" />
            {creatingUser ? 'Adding...' : 'Add User'}
          </button>
        </div>
      </form>

      <div className="bg-white border border-gray-200 shadow-sm">
        <div className="p-4 border-b border-gray-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <h2 className="text-sm font-semibold text-gray-900">Users List</h2>
          <div className="relative w-full sm:w-64">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search users..."
              className="w-full pl-9 pr-3 py-1.5 border border-gray-300 text-xs"
            />
          </div>
        </div>

        {loading ? (
          <div className="p-4">
            <TableSkeleton rows={5} cols={9} />
          </div>
        ) : filteredUsers.length === 0 ? (
          <div className="p-8 text-center text-sm text-gray-500">No System Users found.</div>
        ) : (
          <div>
            <table className="w-full text-xs border-collapse">
              <thead className="bg-gray-50">
                <tr className="border-b border-gray-200 text-[11px] uppercase tracking-wider text-gray-600">
                  <th className="px-2.5 py-2.5 text-left">#</th>
                  <th className="px-2.5 py-2.5 text-left">Name</th>
                  <th className="px-2.5 py-2.5 text-left">User Name</th>
                  <th className="px-2.5 py-2.5 text-left">Email ID</th>
                  <th className="px-2.5 py-2.5 text-left">Mobile</th>
                  <th className="px-2.5 py-2.5 text-left">Designation</th>
                  <th className="px-2.5 py-2.5 text-left">Password</th>
                  <th className="px-2.5 py-2.5 text-left">Status</th>
                  <th className="px-2.5 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {pagedUsers.map((u, idx) => {
                  const isActive = (u.account_status || u.status || '').toLowerCase() === 'active';
                  return (
                    <tr key={u.id} className="hover:bg-gray-50/50">
                      <td className="px-2.5 py-2.5 text-gray-500">{(safePage - 1) * PAGE_SIZE + idx + 1}</td>
                      <td className="px-2.5 py-2.5 font-medium text-gray-900">{u.full_name || u.name}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{u.username || '—'}</td>
                      <td className="px-2.5 py-2.5 text-gray-700 break-all">{u.email}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{u.phone_number || '—'}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{u.designation || u.role_name || 'ADMIN'}</td>
                      <td className="px-2.5 py-2.5 font-mono text-xs text-gray-700">
                        {u.display_password || '••••••••'}
                      </td>
                      <td className="px-2.5 py-2.5">
                        <button
                          type="button"
                          onClick={() => handleToggleStatus(u)}
                          disabled={updatingUserId === u.id}
                          className="cursor-pointer"
                        >
                          <StatusBadge
                            variant={isActive ? 'green' : 'red'}
                            label={isActive ? 'Active' : 'Inactive'}
                          />
                        </button>
                      </td>
                      <td className="px-2.5 py-2.5 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openPrivilegeModal(u)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100"
                          >
                            <KeyRound className="w-3 h-3" />
                            Privilege
                          </button>
                          <button
                            type="button"
                            onClick={() => setViewUser(u)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200"
                          >
                            <Eye className="w-3 h-3" />
                            View
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(u)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-red-700 bg-red-50 hover:bg-red-100"
                          >
                            <Trash2 className="w-3 h-3" />
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {totalPages > 1 && (
              <div className="px-4 py-3 border-t border-gray-200 flex items-center justify-between text-xs text-gray-600">
                <span>
                  Page {safePage} of {totalPages} ({filteredUsers.length} users)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-2.5 py-1 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="px-2.5 py-1 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {privilegeUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white shadow-xl w-full max-w-3xl max-h-[85vh] flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-blue-600" />
                <div>
                  <h3 className="text-base font-semibold text-gray-900">
                    User Privileges — {privilegeUser.full_name || privilegeUser.name}
                  </h3>
                  <p className="text-xs text-gray-500">@{privilegeUser.username}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setPrivilegeUser(null)}
                className="p-1 text-gray-400 hover:text-gray-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-4">
              {PLATFORM_PERMISSION_MODULES.map((grp) => {
                const codes = grp.items.map((i) => i.code);
                const allChecked = codes.every((c) => selectedPermCodes.includes(c));
                return (
                  <div key={grp.module} className="border border-gray-200 p-3.5">
                    <label className="flex items-center gap-2 font-semibold text-sm text-gray-900 cursor-pointer pb-2 border-b border-gray-100">
                      <input
                        type="checkbox"
                        checked={allChecked}
                        onChange={() => toggleModuleAll(grp.items)}
                        className="border-gray-300 text-blue-600"
                      />
                      <span>{grp.module}</span>
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 pt-2.5">
                      {grp.items.map((item) => (
                        <label
                          key={item.code}
                          className="flex items-center gap-2 text-xs text-gray-700 cursor-pointer"
                        >
                          <input
                            type="checkbox"
                            checked={selectedPermCodes.includes(item.code)}
                            onChange={() => toggleSinglePerm(item.code)}
                            className="border-gray-300 text-blue-600"
                          />
                          <span>{item.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="px-5 py-3.5 border-t border-gray-200 flex justify-end gap-2 bg-gray-50">
              <button
                type="button"
                onClick={() => setPrivilegeUser(null)}
                className="px-4 py-2 text-xs font-medium text-gray-700 bg-white border border-gray-300 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSavePrivileges}
                disabled={savingPrivileges}
                className="px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50"
              >
                {savingPrivileges ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </div>
        </div>
      )}

      {viewUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white shadow-xl w-full max-w-md p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-gray-200 pb-3">
              <h3 className="text-base font-semibold text-gray-900">User Details</h3>
              <button type="button" onClick={() => setViewUser(null)} className="text-gray-400 hover:text-gray-700">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-2 text-sm">
              <div><span className="text-gray-500">Name:</span> <strong>{viewUser.full_name || viewUser.name}</strong></div>
              <div><span className="text-gray-500">User Name:</span> {viewUser.username || '—'}</div>
              <div><span className="text-gray-500">Email ID:</span> {viewUser.email}</div>
              <div><span className="text-gray-500">Mobile:</span> {viewUser.phone_number || '—'}</div>
              <div><span className="text-gray-500">Designation:</span> {viewUser.designation || viewUser.role_name || 'ADMIN'}</div>
              <div><span className="text-gray-500">Status:</span> {viewUser.account_status || viewUser.status || 'active'}</div>
            </div>
            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setViewUser(null)}
                className="px-4 py-1.5 text-xs font-medium bg-gray-100 hover:bg-gray-200 text-gray-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white shadow-xl w-full max-w-sm p-5 space-y-4">
            <h3 className="text-base font-semibold text-gray-900">Confirm Delete</h3>
            <p className="text-sm text-gray-600">
              Are you sure you want to delete <strong>{deleteTarget.full_name || deleteTarget.name}</strong>?
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="px-3.5 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={updatingUserId === deleteTarget.id}
                className="px-3.5 py-1.5 text-xs font-semibold text-white bg-red-600 hover:bg-red-700 disabled:opacity-50"
              >
                {updatingUserId === deleteTarget.id ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
