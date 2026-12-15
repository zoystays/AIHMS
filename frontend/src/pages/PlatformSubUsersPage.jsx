import { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, UserPlus, Plus, Trash2 } from 'lucide-react';
import { platformManagementApi } from '../services/api';
import StatusBadge from '../components/common/StatusBadge';
import { TableSkeleton } from '../components/common/Skeleton';

export default function PlatformSubUsersPage() {
  const [permissions, setPermissions] = useState([]);
  const [roles, setRoles] = useState([]);
  const [subUsers, setSubUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [creatingRole, setCreatingRole] = useState(false);
  const [deletingRoleId, setDeletingRoleId] = useState(null);
  const [creatingUser, setCreatingUser] = useState(false);
  const [updatingUserId, setUpdatingUserId] = useState(null);
  const [togglingPermKey, setTogglingPermKey] = useState('');

  const [roleForm, setRoleForm] = useState({ name: '', description: '', permission_codes: [] });
  const [userForm, setUserForm] = useState({
    full_name: '',
    username: '',
    email: '',
    phone_number: '',
    password: '',
    role_id: '',
    grants: [],
    revokes: [],
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [permRes, roleRes, userRes] = await Promise.all([
        platformManagementApi.getPermissions(),
        platformManagementApi.getRoles(),
        platformManagementApi.getSubUsers(),
      ]);
      const loadedRoles = roleRes?.roles || [];
      setPermissions(permRes?.permissions || []);
      setRoles(loadedRoles);
      setSubUsers(userRes?.sub_users || []);
      if (loadedRoles.length > 0) {
        setUserForm((prev) => (prev.role_id ? prev : { ...prev, role_id: String(loadedRoles[0].id) }));
      }
    } catch (err) {
      setError(err?.message || 'Failed to load Platform Sub-Users.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const toggleRolePerm = (code) => {
    setRoleForm((prev) => {
      const has = prev.permission_codes.includes(code);
      return {
        ...prev,
        permission_codes: has
          ? prev.permission_codes.filter((c) => c !== code)
          : [...prev.permission_codes, code],
      };
    });
  };

  const handleCreateRole = async (e) => {
    e.preventDefault();
    if (creatingRole) return;
    setError('');
    setNotice('');
    setCreatingRole(true);
    try {
      const res = await platformManagementApi.createRole(roleForm);
      setRoles((prev) => [...prev, res.role]);
      setUserForm((prev) => (prev.role_id ? prev : { ...prev, role_id: String(res.role.id) }));
      setRoleForm({ name: '', description: '', permission_codes: [] });
      setNotice(`Platform role "${res.role.name}" created.`);
    } catch (err) {
      setError(err?.message || 'Failed to create role.');
    } finally {
      setCreatingRole(false);
    }
  };

  const handleDeleteRole = async (roleId) => {
    if (deletingRoleId !== null) return;
    setError('');
    setNotice('');
    setDeletingRoleId(roleId);
    try {
      await platformManagementApi.deleteRole(roleId);
      setRoles((prev) => prev.filter((r) => r.id !== roleId));
      setNotice('Platform role deleted.');
    } catch (err) {
      setError(err?.message || 'Failed to delete role.');
    } finally {
      setDeletingRoleId(null);
    }
  };

  const handleCreateSubUser = async (e) => {
    e.preventDefault();
    if (creatingUser) return;
    setError('');
    setNotice('');
    setCreatingUser(true);
    try {
      const res = await platformManagementApi.createSubUser({
        ...userForm,
        role_id: Number(userForm.role_id),
      });
      setSubUsers((prev) => [res.sub_user, ...prev]);
      setUserForm((prev) => ({
        ...prev,
        full_name: '',
        username: '',
        email: '',
        phone_number: '',
        password: '',
        grants: [],
        revokes: [],
      }));
      setNotice(
        `Platform Sub-User "${res.sub_user.full_name}" created with status "pending". Activate when ready.`
      );
    } catch (err) {
      setError(err?.message || 'Failed to create Platform Sub-User.');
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
        `Platform Sub-User "${u.full_name}" is now ${res.sub_user?.account_status || nextStatus}.`
      );
    } catch (err) {
      setError(err?.message || 'Failed to update status.');
    } finally {
      setUpdatingUserId(null);
    }
  };

  const handleToggleOverride = async (u, permCode, mode) => {
    const permKey = `${u.id}:${permCode}`;
    if (togglingPermKey) return;
    setError('');
    setNotice('');
    const grants = new Set(u.grants || []);
    const revokes = new Set(u.revokes || []);
    if (mode === 'grant') {
      if (grants.has(permCode)) grants.delete(permCode);
      else {
        grants.add(permCode);
        revokes.delete(permCode);
      }
    } else {
      if (revokes.has(permCode)) revokes.delete(permCode);
      else {
        revokes.add(permCode);
        grants.delete(permCode);
      }
    }
    setTogglingPermKey(permKey);
    try {
      const res = await platformManagementApi.updateSubUser(u.id, {
        grants: Array.from(grants),
        revokes: Array.from(revokes),
      });
      setSubUsers((prev) => prev.map((row) => (row.id === u.id ? res.sub_user : row)));
      setNotice(`Updated "${permCode}" permission for ${u.full_name}.`);
    } catch (err) {
      setError(err?.message || 'Failed to update permission override.');
    } finally {
      setTogglingPermKey('');
    }
  };

  return (
    <div className="space-y-6 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
          Platform Sub Users &amp; Custom Roles
        </h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          Create custom internal roles, manage Platform Sub-Users, and assign module/action overrides.
          Login URL: <code>/login</code>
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

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Custom Role Builder */}
        <form
          onSubmit={handleCreateRole}
          className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
        >
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#0E63C6]" />
            <h2 className="text-sm font-bold text-slate-900">Create Platform Role</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              required
              value={roleForm.name}
              onChange={(e) => setRoleForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="Role Name (e.g. Support Agent)"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
            <input
              type="text"
              value={roleForm.description}
              onChange={(e) => setRoleForm((p) => ({ ...p, description: e.target.value }))}
              placeholder="Description"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            {permissions.map((perm) => {
              const checked = roleForm.permission_codes.includes(perm.code);
              return (
                <button
                  key={perm.code}
                  type="button"
                  onClick={() => toggleRolePerm(perm.code)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium border cursor-pointer ${
                    checked
                      ? 'bg-[#0E63C6] text-white border-[#0E63C6]'
                      : 'bg-slate-50 text-slate-600 border-slate-200'
                  }`}
                >
                  {perm.code}
                </button>
              );
            })}
          </div>
          <button
            type="submit"
            disabled={creatingRole}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            {creatingRole ? 'Saving...' : 'Save Role'}
          </button>

          {roles.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="text-xs font-semibold text-slate-600">Existing Roles</div>
              {roles.map((r) => (
                <div
                  key={r.id}
                  className="flex items-center justify-between gap-2 text-xs bg-slate-50 rounded-lg px-3 py-2"
                >
                  <div>
                    <span className="font-semibold text-slate-900">{r.name}</span>
                    <span className="ml-2 text-slate-500">
                      ({(r.permission_codes || []).join(', ') || 'no permissions'})
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={deletingRoleId === r.id}
                    onClick={() => handleDeleteRole(r.id)}
                    className="inline-flex items-center gap-1 text-red-500 hover:text-red-700 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer text-[11px] font-medium"
                    title="Delete role"
                  >
                    {deletingRoleId === r.id ? 'Deleting...' : <Trash2 className="w-3.5 h-3.5" />}
                  </button>
                </div>
              ))}
            </div>
          )}
        </form>

        {/* Create Platform Sub-User */}
        <form
          onSubmit={handleCreateSubUser}
          className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
        >
          <div className="flex items-center gap-2">
            <UserPlus className="w-4 h-4 text-[#0E63C6]" />
            <h2 className="text-sm font-bold text-slate-900">Create Platform Sub-User</h2>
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
            <select
              required
              value={userForm.role_id}
              onChange={(e) => setUserForm((p) => ({ ...p, role_id: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs sm:col-span-2"
            >
              <option value="">Select Platform Role</option>
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={roles.length === 0 || creatingUser}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold cursor-pointer"
          >
            <UserPlus className="w-3.5 h-3.5" />
            {creatingUser ? 'Creating...' : 'Create Sub-User (Pending Activation)'}
          </button>
        </form>
      </div>

      {/* Sub-Users List */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={5} cols={5} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px] min-w-[800px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-3 px-4">Employee</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Effective Permissions (Click to Grant/Revoke)</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {subUsers.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-xs text-slate-500">
                      No Platform Sub-Users created yet.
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
                      <td className="py-3 px-4 text-xs font-medium">{u.role_name}</td>
                      <td className="py-3 px-4">
                        <div className="flex flex-wrap gap-1">
                          {permissions.map((perm) => {
                            const active = (u.effective_permissions || []).includes(perm.code);
                            const permKey = `${u.id}:${perm.code}`;
                            const isToggling = togglingPermKey === permKey;
                            return (
                              <button
                                key={perm.code}
                                type="button"
                                disabled={Boolean(togglingPermKey)}
                                onClick={() =>
                                  handleToggleOverride(u, perm.code, active ? 'revoke' : 'grant')
                                }
                                className={`px-2 py-0.5 rounded text-[10.5px] font-medium disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer ${
                                  active
                                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                    : 'bg-slate-50 text-slate-400 border border-slate-200'
                                }`}
                              >
                                {isToggling ? 'Updating...' : perm.code}
                              </button>
                            );
                          })}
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
