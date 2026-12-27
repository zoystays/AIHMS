import { useCallback, useEffect, useMemo, useState } from 'react';
import { Eye, KeyRound, Search, ShieldCheck, Trash2, UserPlus, X } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import StatusBadge from '../../components/common/StatusBadge';
import { TableSkeleton } from '../../components/common/Skeleton';

const PERMISSION_MODULES = [
  {
    module: 'Dashboard',
    items: [{ label: 'Dashboard', code: 'dashboard.view' }],
  },
  {
    module: 'Bookings',
    items: [
      { label: 'Make A Reservation', code: 'bookings.create' },
      { label: 'Modify Reservation', code: 'bookings.manage' },
      { label: 'Hold Booking', code: 'bookings.hold' },
      { label: 'Booking Report', code: 'bookings.view' },
      { label: 'Today Check (In-Out)', code: 'bookings.checkin_checkout' },
      { label: 'Failed Booking', code: 'bookings.failed' },
      { label: 'Credit Report', code: 'bookings.credit_report' },
    ],
  },
  {
    module: 'Room Management',
    items: [
      { label: 'Availability Calendar', code: 'rooms.manage' },
      { label: 'Availability Calendar (Readonly)', code: 'rooms.view' },
      { label: 'Room Chart', code: 'rooms.chart' },
      { label: 'Room Chart (Readonly)', code: 'rooms.chart_view' },
      { label: 'Room and Rate Plan', code: 'rooms.rate_plan' },
    ],
  },
  {
    module: 'Rate Management',
    items: [
      { label: 'Update Rates', code: 'rates.manage' },
      { label: 'View Rates', code: 'rates.view' },
    ],
  },
  {
    module: 'Hotel Details',
    items: [
      { label: 'Property Profile', code: 'property.view' },
      { label: 'Booking Engine CMS', code: 'booking_engine.manage' },
    ],
  },
  {
    module: 'User Management',
    items: [
      { label: 'Guest Management', code: 'guests.view' },
      { label: 'In House Users', code: 'staff.view' },
    ],
  },
  {
    module: 'Reports',
    items: [
      { label: 'Reports Access', code: 'reports.view' },
      { label: 'Revenue & Occupancy Reports', code: 'reports.financial' },
    ],
  },
  {
    module: 'Housekeeping & POS',
    items: [
      { label: 'Housekeeping', code: 'housekeeping.view' },
      { label: 'Point Of Sale', code: 'pos.view' },
      { label: 'Branding', code: 'branding.manage' },
    ],
  },
];

export default function HotelStaffManagementPage() {
  const { isHotelOwner, isSuperAdminHotelMode } = useAuth();
  const canManage = isHotelOwner || isSuperAdminHotelMode;

  const [permissions, setPermissions] = useState([]);
  const [roles, setRoles] = useState([]);
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [createdPasswordBanner, setCreatedPasswordBanner] = useState(null);
  const [search, setSearch] = useState('');

  const [creatingStaff, setCreatingStaff] = useState(false);
  const [updatingStaffId, setUpdatingStaffId] = useState(null);
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    phone_number: '',
    designation: '',
    username: '',
    password: '',
  });

  // Modals
  const [privilegeUser, setPrivilegeUser] = useState(null);
  const [selectedPermCodes, setSelectedPermCodes] = useState([]);
  const [savingPrivileges, setSavingPrivileges] = useState(false);
  const [viewUser, setViewUser] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [page, setPage] = useState(1);
  const PAGE_SIZE = 8;

  const loadAll = useCallback(async () => {
    const totalPages = Math.max(1, Math.ceil(filteredStaff.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedStaff = filteredStaff.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  if (!canManage) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const [permRes, roleRes, staffRes] = await Promise.all([
        isSuperAdminHotelMode
          ? Promise.resolve({ permissions: [] })
          : hotelOwnerApi.getStaffPermissions(),
        hotelOwnerApi.getStaffRoles(),
        hotelOwnerApi.getStaffMembers(),
      ]);
      setPermissions(permRes?.permissions || []);
      setRoles(roleRes?.roles || []);
      setStaff(staffRes?.staff || []);
    } catch (err) {
      setError(err?.message || 'Failed to load In House Users.');
    } finally {
      setLoading(false);
    }
  }, [canManage]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const backendPermSet = useMemo(
    () => new Set((permissions || []).map((p) => p.code || p)),
    [permissions]
  );

  const filteredStaff = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return staff;
    return staff.filter(
      (s) =>
        (s.full_name || '').toLowerCase().includes(q) ||
        (s.username || '').toLowerCase().includes(q) ||
        (s.email || '').toLowerCase().includes(q) ||
        (s.phone_number || '').toLowerCase().includes(q) ||
        (s.designation || '').toLowerCase().includes(q)
    );
  }, [staff, search]);

  const totalPages = Math.max(1, Math.ceil(filteredStaff.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedStaff = filteredStaff.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  if (!canManage) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6 max-w-2xl text-sm text-red-700">
        Only the respective authenticated Hotel Owner can manage In House Users and their privileges.
      </div>
    );
  }

  const handleCreateUser = async (e) => {
    e.preventDefault();
    if (creatingStaff) return;
    setError('');
    setNotice('');
    setCreatedPasswordBanner(null);

    if (!form.full_name.trim() || !form.email.trim() || !form.username.trim() || !form.password) {
      setError('Name, Email ID, User Name, and Password are required.');
      return;
    }

    setCreatingStaff(true);
    try {
      let defaultRoleId = roles[0]?.id;
      if (!defaultRoleId) {
        const createdRole = await hotelOwnerApi.createStaffRole({
          name: 'In House Staff',
          description: 'Default In House User role',
          permission_codes: ['dashboard.view'],
        });
        defaultRoleId = createdRole?.role?.id || createdRole?.id;
      }

      await hotelOwnerApi.createStaffMember({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone_number: form.phone_number.trim(),
        designation: form.designation.trim(),
        username: form.username.trim(),
        password: form.password,
        role_id: Number(defaultRoleId),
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
      setNotice('In House User created successfully.');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to create user.');
    } finally {
      setCreatingStaff(false);
    }
  };

  const handleToggleStatus = async (member) => {
    if (updatingStaffId) return;
    setUpdatingStaffId(member.id);
    setError('');
    setNotice('');
    try {
      const nextStatus = (member.account_status || '').toLowerCase() === 'active' ? 'inactive' : 'active';
      await hotelOwnerApi.updateStaffMember(member.id, { account_status: nextStatus });
      setNotice(`Updated ${member.full_name} status to ${nextStatus}.`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to update user status.');
    } finally {
      setUpdatingStaffId(null);
    }
  };

  const openPrivilegeModal = (member) => {
    const memberRole = roles.find((r) => Number(r.id) === Number(member.role_id));
    const existingCodes = memberRole?.permission_codes || member.permission_codes || [];
    setSelectedPermCodes([...existingCodes]);
    setPrivilegeUser(member);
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
      const validCodes =
        backendPermSet.size > 0
          ? selectedPermCodes.filter((c) => backendPermSet.has(c))
          : selectedPermCodes;

      const roleName = `User-${privilegeUser.username}-Privileges`;
      const existingCustomRole = roles.find((r) => r.name === roleName);
      let targetRoleId = existingCustomRole?.id;

      if (targetRoleId) {
        await hotelOwnerApi.updateStaffRole(targetRoleId, {
          name: roleName,
          description: `Privileges for ${privilegeUser.full_name}`,
          permission_codes: validCodes,
        });
      } else {
        const created = await hotelOwnerApi.createStaffRole({
          name: roleName,
          description: `Privileges for ${privilegeUser.full_name}`,
          permission_codes: validCodes,
        });
        targetRoleId = created?.role?.id || created?.id;
      }

      if (targetRoleId && Number(privilegeUser.role_id) !== Number(targetRoleId)) {
        await hotelOwnerApi.updateStaffMember(privilegeUser.id, { role_id: Number(targetRoleId) });
      }

      setPrivilegeUser(null);
      setNotice(`Saved privileges for ${privilegeUser.full_name}.`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to save user privileges.');
    } finally {
      setSavingPrivileges(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || updatingStaffId) return;
    setUpdatingStaffId(deleteTarget.id);
    setError('');
    setNotice('');
    try {
      await hotelOwnerApi.deleteStaffMember(deleteTarget.id);
      setNotice(`Deleted user ${deleteTarget.full_name}.`);
      setDeleteTarget(null);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to delete user.');
    } finally {
      setUpdatingStaffId(null);
    }
  };

  return (
    <div className="space-y-5 max-w-7xl">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">In House Users</h1>
        <p className="text-xs text-gray-500 mt-0.5">
          Create and manage property staff accounts, status, and module privileges.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-lg text-sm">
          {error}
        </div>
      )}
      {notice && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2.5 rounded-lg text-sm">
          {notice}
        </div>
      )}
      {createdPasswordBanner && (
        <div className="bg-blue-50 border border-blue-200 text-blue-900 px-4 py-3 rounded-lg text-xs flex items-center justify-between gap-3">
          <div>
            User <strong>{createdPasswordBanner.username}</strong> created. Initial password:{' '}
            <code className="px-1.5 py-0.5 bg-white border border-blue-200 rounded font-mono">
              {createdPasswordBanner.password}
            </code>{' '}
            (shown once at creation time).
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

      {/* Create User */}
      <form
        onSubmit={handleCreateUser}
        className="bg-white border border-gray-200 rounded-xl p-5 shadow-sm space-y-4"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-gray-900">
          <UserPlus className="w-4 h-4 text-blue-600" />
          <span>Create User</span>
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
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Email ID *</label>
            <input
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="user@hotel.com"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Mobile</label>
            <input
              type="text"
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              placeholder="Mobile Number"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Designation</label>
            <input
              type="text"
              value={form.designation}
              onChange={(e) => setForm({ ...form, designation: e.target.value })}
              placeholder="e.g. Front Desk Manager"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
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
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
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
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={creatingStaff}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
          >
            <UserPlus className="w-3.5 h-3.5" />
            {creatingStaff ? 'Adding...' : 'Add User'}
          </button>
        </div>
      </form>

      {/* Users List */}
      <div className="bg-white border border-gray-200 rounded-xl shadow-sm">
        <div className="p-4 border-b border-gray-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <h2 className="text-sm font-semibold text-gray-900">Users List</h2>
          <div className="relative w-full sm:w-64">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search users..."
              className="w-full pl-9 pr-3 py-1.5 border border-gray-300 rounded-lg text-xs"
            />
          </div>
        </div>

        {loading ? (
          <div className="p-4">
            <TableSkeleton rows={5} cols={9} />
          </div>
        ) : filteredStaff.length === 0 ? (
          <div className="p-8 text-center text-sm text-gray-500">
            No In House Users found.
          </div>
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
                {pagedStaff.map((member, idx) => {
                  const isActive = (member.account_status || '').toLowerCase() === 'active';
                  return (
                    <tr key={member.id} className="hover:bg-gray-50/50">
                      <td className="px-2.5 py-2.5 text-gray-500">{(safePage - 1) * PAGE_SIZE + idx + 1}</td>
                      <td className="px-2.5 py-2.5 font-medium text-gray-900">{member.full_name}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{member.username}</td>
                      <td className="px-2.5 py-2.5 text-gray-700 break-all">{member.email}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{member.phone_number || '—'}</td>
                      <td className="px-2.5 py-2.5 text-gray-700">{member.designation || member.role_name || '—'}</td>
                      <td className="px-2.5 py-2.5 font-mono text-xs text-gray-700">
                        {member.display_password || '••••••••'}
                      </td>
                      <td className="px-2.5 py-2.5">
                        <button
                          type="button"
                          onClick={() => handleToggleStatus(member)}
                          disabled={updatingStaffId === member.id}
                          className="cursor-pointer"
                          title="Click to toggle Active / Inactive"
                        >
                          <StatusBadge
                            variant={isActive ? 'green' : 'red'}
                            label={isActive ? 'Active' : 'Inactive'}
                          />
                        </button>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openPrivilegeModal(member)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-blue-700 bg-blue-50 hover:bg-blue-100 rounded"
                          >
                            <KeyRound className="w-3 h-3" />
                            Privilege
                          </button>
                          <button
                            type="button"
                            onClick={() => setViewUser(member)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded"
                          >
                            <Eye className="w-3 h-3" />
                            View
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(member)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-red-700 bg-red-50 hover:bg-red-100 rounded"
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
                  Page {safePage} of {totalPages} ({filteredStaff.length} users)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-2.5 py-1 border border-gray-300 rounded bg-white hover:bg-gray-50 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="px-2.5 py-1 border border-gray-300 rounded bg-white hover:bg-gray-50 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Privilege Modal */}
      {privilegeUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-3xl max-h-[85vh] flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-blue-600" />
                <div>
                  <h3 className="text-base font-semibold text-gray-900">
                    User Privileges — {privilegeUser.full_name}
                  </h3>
                  <p className="text-xs text-gray-500">@{privilegeUser.username}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setPrivilegeUser(null)}
                className="p-1 rounded text-gray-400 hover:text-gray-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-4">
              {PERMISSION_MODULES.map((grp) => {
                const codes = grp.items.map((i) => i.code);
                const allChecked = codes.every((c) => selectedPermCodes.includes(c));
                return (
                  <div key={grp.module} className="border border-gray-200 rounded-lg p-3.5">
                    <label className="flex items-center gap-2 font-semibold text-sm text-gray-900 cursor-pointer pb-2 border-b border-gray-100">
                      <input
                        type="checkbox"
                        checked={allChecked}
                        onChange={() => toggleModuleAll(grp.items)}
                        className="rounded border-gray-300 text-blue-600"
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
                            className="rounded border-gray-300 text-blue-600"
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
                className="px-4 py-2 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSavePrivileges}
                disabled={savingPrivileges}
                className="px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
              >
                {savingPrivileges ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* View User Modal */}
      {viewUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-gray-200 pb-3">
              <h3 className="text-base font-semibold text-gray-900">User Details</h3>
              <button type="button" onClick={() => setViewUser(null)} className="text-gray-400 hover:text-gray-700">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-2 text-sm">
              <div><span className="text-gray-500">Name:</span> <strong>{viewUser.full_name}</strong></div>
              <div><span className="text-gray-500">User Name:</span> {viewUser.username}</div>
              <div><span className="text-gray-500">Email ID:</span> {viewUser.email}</div>
              <div><span className="text-gray-500">Mobile:</span> {viewUser.phone_number || '—'}</div>
              <div><span className="text-gray-500">Designation:</span> {viewUser.designation || '—'}</div>
              <div><span className="text-gray-500">Status:</span> {viewUser.account_status || 'active'}</div>
            </div>
            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setViewUser(null)}
                className="px-4 py-1.5 text-xs font-medium bg-gray-100 hover:bg-gray-200 rounded-lg text-gray-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-sm p-5 space-y-4">
            <h3 className="text-base font-semibold text-gray-900">Confirm Delete</h3>
            <p className="text-sm text-gray-600">
              Are you sure you want to delete <strong>{deleteTarget.full_name}</strong> (@{deleteTarget.username})?
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="px-3.5 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={updatingStaffId === deleteTarget.id}
                className="px-3.5 py-1.5 text-xs font-semibold text-white bg-red-600 hover:bg-red-700 rounded-lg disabled:opacity-50"
              >
                {updatingStaffId === deleteTarget.id ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
