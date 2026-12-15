import { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, UserPlus, Plus, Trash2 } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import StatusBadge from '../../components/common/StatusBadge';
import { TableSkeleton } from '../../components/common/Skeleton';

export default function HotelStaffManagementPage() {
  const { isHotelOwner, isSuperAdminHotelMode } = useAuth();
  const [permissions, setPermissions] = useState([]);
  const [roles, setRoles] = useState([]);
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [roleForm, setRoleForm] = useState({ name: '', description: '', permission_codes: [] });
  const [staffForm, setStaffForm] = useState({
    full_name: '',
    username: '',
    email: '',
    phone_number: '',
    password: '',
    role_id: '',
  });

  const canManage = isHotelOwner && !isSuperAdminHotelMode;

  const loadAll = useCallback(async () => {
    if (!canManage) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const [permRes, roleRes, staffRes] = await Promise.all([
        hotelOwnerApi.getStaffPermissions(),
        hotelOwnerApi.getStaffRoles(),
        hotelOwnerApi.getStaffMembers(),
      ]);
      const loadedRoles = roleRes?.roles || [];
      setPermissions(permRes?.permissions || []);
      setRoles(loadedRoles);
      setStaff(staffRes?.staff || []);
      if (loadedRoles.length > 0 && !staffForm.role_id) {
        setStaffForm((prev) => ({ ...prev, role_id: String(loadedRoles[0].id) }));
      }
    } catch (err) {
      setError(err?.message || 'Failed to load hotel staff management.');
    } finally {
      setLoading(false);
    }
  }, [canManage, staffForm.role_id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  if (!canManage) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6 max-w-2xl text-sm text-red-700">
        Only the respective Hotel Owner can manage hotel staff and custom roles.
      </div>
    );
  }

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
    setError('');
    setNotice('');
    try {
      const res = await hotelOwnerApi.createStaffRole(roleForm);
      setRoles((prev) => [...prev, res.role]);
      setRoleForm({ name: '', description: '', permission_codes: [] });
      setNotice(`Hotel role "${res.role.name}" created.`);
    } catch (err) {
      setError(err?.message || 'Failed to create hotel role.');
    }
  };

  const handleDeleteRole = async (roleId) => {
    setError('');
    setNotice('');
    try {
      await hotelOwnerApi.deleteStaffRole(roleId);
      setRoles((prev) => prev.filter((r) => r.id !== roleId));
      setNotice('Hotel role deleted.');
    } catch (err) {
      setError(err?.message || 'Failed to delete role.');
    }
  };

  const handleCreateStaff = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    try {
      const res = await hotelOwnerApi.createStaffMember({
        ...staffForm,
        role_id: Number(staffForm.role_id),
      });
      setStaff((prev) => [res.staff, ...prev]);
      setStaffForm((prev) => ({
        ...prev,
        full_name: '',
        username: '',
        email: '',
        phone_number: '',
        password: '',
      }));
      setNotice(
        `Staff member "${res.staff.full_name}" created with status "pending". Activate when ready.`
      );
    } catch (err) {
      setError(err?.message || 'Failed to create hotel staff member.');
    }
  };

  const handleStatusChange = async (member, nextStatus) => {
    setError('');
    try {
      const res = await hotelOwnerApi.updateStaffMember(member.id, { account_status: nextStatus });
      setStaff((prev) => prev.map((row) => (row.id === member.id ? res.staff : row)));
    } catch (err) {
      setError(err?.message || 'Failed to update staff status.');
    }
  };

  const handleToggleOverride = async (member, permCode, mode) => {
    setError('');
    const grants = new Set(member.grants || []);
    const revokes = new Set(member.revokes || []);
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
    try {
      const res = await hotelOwnerApi.updateStaffMember(member.id, {
        grants: Array.from(grants),
        revokes: Array.from(revokes),
      });
      setStaff((prev) => prev.map((row) => (row.id === member.id ? res.staff : row)));
    } catch (err) {
      setError(err?.message || 'Failed to update staff permission override.');
    }
  };

  return (
    <div className="space-y-6 max-w-[1440px] mx-auto">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
          Hotel Staff &amp; Role Management
        </h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          Create property-scoped roles and staff accounts. Staff Login URL:{' '}
          <code>/hotel/staff/login</code>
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
        <form
          onSubmit={handleCreateRole}
          className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
        >
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#0E63C6]" />
            <h2 className="text-sm font-bold text-slate-900">Create Hotel Role</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              required
              value={roleForm.name}
              onChange={(e) => setRoleForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="Role Name (e.g. Front Desk)"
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
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] text-white text-xs font-semibold cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Save Hotel Role
          </button>

          {roles.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="text-xs font-semibold text-slate-600">Existing Property Roles</div>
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
                    onClick={() => handleDeleteRole(r.id)}
                    className="text-red-500 hover:text-red-700 cursor-pointer"
                    title="Delete role"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </form>

        <form
          onSubmit={handleCreateStaff}
          className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
        >
          <div className="flex items-center gap-2">
            <UserPlus className="w-4 h-4 text-[#0E63C6]" />
            <h2 className="text-sm font-bold text-slate-900">Create Hotel Staff Account</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              required
              value={staffForm.full_name}
              onChange={(e) => setStaffForm((p) => ({ ...p, full_name: e.target.value }))}
              placeholder="Full Name"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
            <input
              type="text"
              required
              value={staffForm.username}
              onChange={(e) => setStaffForm((p) => ({ ...p, username: e.target.value }))}
              placeholder="Username"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
            <input
              type="email"
              required
              value={staffForm.email}
              onChange={(e) => setStaffForm((p) => ({ ...p, email: e.target.value }))}
              placeholder="Email"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
            <input
              type="password"
              required
              value={staffForm.password}
              onChange={(e) => setStaffForm((p) => ({ ...p, password: e.target.value }))}
              placeholder="Strong Password"
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
            <select
              required
              value={staffForm.role_id}
              onChange={(e) => setStaffForm((p) => ({ ...p, role_id: e.target.value }))}
              className="px-3 py-2 rounded-lg border border-slate-200 text-xs sm:col-span-2"
            >
              <option value="">Select Hotel Role</option>
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={roles.length === 0}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
          >
            <UserPlus className="w-3.5 h-3.5" />
            Create Staff (Pending Activation)
          </button>
        </form>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {loading ? (
          <TableSkeleton rows={5} cols={5} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px] min-w-[800px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-3 px-4">Staff Member</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Effective Permissions (Click to Grant/Revoke)</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {staff.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-xs text-slate-500">
                      No hotel staff created yet.
                    </td>
                  </tr>
                ) : (
                  staff.map((m) => (
                    <tr key={m.id}>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-900">{m.full_name}</div>
                        <div className="text-xs text-slate-500">
                          {m.username} · {m.email}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-xs font-medium">{m.role_name}</td>
                      <td className="py-3 px-4">
                        <div className="flex flex-wrap gap-1">
                          {permissions.map((perm) => {
                            const active = (m.effective_permissions || []).includes(perm.code);
                            return (
                              <button
                                key={perm.code}
                                type="button"
                                onClick={() =>
                                  handleToggleOverride(m, perm.code, active ? 'revoke' : 'grant')
                                }
                                className={`px-2 py-0.5 rounded text-[10.5px] font-medium cursor-pointer ${
                                  active
                                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                    : 'bg-slate-50 text-slate-400 border border-slate-200'
                                }`}
                              >
                                {perm.code}
                              </button>
                            );
                          })}
                        </div>
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge
                          label={m.account_status}
                          variant={m.account_status === 'active' ? 'green' : 'orange'}
                        />
                      </td>
                      <td className="py-3 px-4 text-right">
                        {m.account_status !== 'active' ? (
                          <button
                            type="button"
                            onClick={() => handleStatusChange(m, 'active')}
                            className="px-2.5 py-1 rounded bg-emerald-600 text-white text-xs font-semibold cursor-pointer"
                          >
                            Activate
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleStatusChange(m, 'inactive')}
                            className="px-2.5 py-1 rounded bg-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
                          >
                            Deactivate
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
