import { useCallback, useEffect, useState } from 'react';
import { ExternalLink, Globe, KeyRound, Pencil, Plus, Save } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';

export default function HotelOtaPage() {
  const { user, selectedPropertyId } = useAuth();
  const [activeTab, setActiveTab] = useState('credentials');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Credentials state
  const [credentials, setCredentials] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [credForm, setCredForm] = useState({
    channel_name: '',
    hotel_id_code: '',
    username: '',
    password: '',
    portal_url: '',
  });

  // Room Mapping state
  const [roomTypes, setRoomTypes] = useState([]);
  const [roomMappings, setRoomMappings] = useState([]);

  // Rate Plan Mapping state
  const [ratePlans, setRatePlans] = useState([]);
  const [ratePlanMappings, setRatePlanMappings] = useState([]);

  const roleUpper = (user?.role || '').toUpperCase();
  const isStrictOwner =
    ['HOTEL_OWNER', 'SUPER_ADMIN'].includes(roleUpper) ||
    (roleUpper === 'ADMIN' && Array.isArray(user?.permissions) && user.permissions.includes('hotels.access'));

  const loadData = useCallback(async () => {
    if (!isStrictOwner) {
      setLoading(false);
      setError('Only authenticated Hotel Owners can access OTA Management.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const [credRes, rmRes, rpRes] = await Promise.all([
        hotelOwnerApi.getOtaCredentials(),
        hotelOwnerApi.getOtaRoomMappings(),
        hotelOwnerApi.getOtaRatePlanMappings(),
      ]);
      setCredentials(credRes?.credentials || []);
      setRoomTypes(rmRes?.room_types || []);
      setRoomMappings(rmRes?.mappings || []);
      setRatePlans(rpRes?.rate_plans || []);
      setRatePlanMappings(rpRes?.mappings || []);
    } catch (err) {
      setError(err?.message || 'Failed to load OTA Management data.');
    } finally {
      setLoading(false);
    }
  }, [isStrictOwner, selectedPropertyId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleOpenAdd = () => {
    setEditingId(null);
    setCredForm({
      channel_name: '',
      hotel_id_code: '',
      username: '',
      password: '',
      portal_url: '',
    });
    setShowForm(true);
    setError('');
    setSuccessMsg('');
  };

  const handleOpenEdit = (item) => {
    setEditingId(item.id);
    setCredForm({
      channel_name: item.channel_name || '',
      hotel_id_code: item.hotel_id_code || '',
      username: item.username || '',
      password: item.password || '',
      portal_url: item.portal_url || '',
    });
    setShowForm(true);
    setError('');
    setSuccessMsg('');
  };

  const handleSaveCredential = async (e) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      if (editingId) {
        await hotelOwnerApi.updateOtaCredential(editingId, credForm);
        setSuccessMsg('OTA credential updated.');
      } else {
        await hotelOwnerApi.createOtaCredential(credForm);
        setSuccessMsg('OTA credential added.');
      }
      setShowForm(false);
      await loadData();
    } catch (err) {
      setError(err?.message || 'Failed to save OTA credential.');
    } finally {
      setSaving(false);
    }
  };

  const updateRoomMappingField = (roomTypeId, channelName, field, value) => {
    setRoomMappings((prev) => {
      const idx = prev.findIndex(
        (m) => m.room_type_id === roomTypeId && m.channel_name === channelName
      );
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = { ...next[idx], [field]: value };
        return next;
      }
      return [
        ...prev,
        {
          room_type_id: roomTypeId,
          channel_name: channelName,
          ota_room_id: '',
          ota_room_name: '',
          [field]: value,
        },
      ];
    });
  };

  const handleSaveRoomMappings = async () => {
    if (saving) return;
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      const res = await hotelOwnerApi.saveOtaRoomMappings(roomMappings);
      setRoomMappings(res?.mappings || []);
      setSuccessMsg('Room mappings saved.');
    } catch (err) {
      setError(err?.message || 'Failed to save room mappings.');
    } finally {
      setSaving(false);
    }
  };

  const updateRatePlanMappingField = (ratePlanId, channelName, field, value) => {
    setRatePlanMappings((prev) => {
      const idx = prev.findIndex(
        (m) => m.rate_plan_id === ratePlanId && m.channel_name === channelName
      );
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = { ...next[idx], [field]: value };
        return next;
      }
      return [
        ...prev,
        {
          rate_plan_id: ratePlanId,
          channel_name: channelName,
          ota_rate_plan_id: '',
          ota_rate_plan_name: '',
          [field]: value,
        },
      ];
    });
  };

  const handleSaveRatePlanMappings = async () => {
    if (saving) return;
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      const res = await hotelOwnerApi.saveOtaRatePlanMappings(ratePlanMappings);
      setRatePlanMappings(res?.mappings || []);
      setSuccessMsg('Rate plan mappings saved.');
    } catch (err) {
      setError(err?.message || 'Failed to save rate plan mappings.');
    } finally {
      setSaving(false);
    }
  };

  const channelNames = credentials.map((c) => c.channel_name);
  const defaultChannel = channelNames[0] || 'Booking.com';

  return (
    <div className="space-y-5 max-w-6xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <Globe className="w-5 h-5 text-blue-600" />
            <span>OTA Management</span>
          </h1>
          <p className="text-xs text-gray-500 mt-0.5">
            Manage OTA credentials, room mappings, and rate plan mappings for your property.
          </p>
        </div>
        {activeTab === 'credentials' && isStrictOwner && (
          <button
            type="button"
            onClick={handleOpenAdd}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg"
          >
            <Plus className="w-3.5 h-3.5" />
            Add OTA Credential
          </button>
        )}
      </div>

      <div className="flex border-b border-gray-200 gap-6">
        {[
          { id: 'credentials', label: 'Credentials' },
          { id: 'room-mapping', label: 'Room Mapping' },
          { id: 'rate-plan-mapping', label: 'Rate Plan Mapping' },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => {
              setActiveTab(tab.id);
              setError('');
              setSuccessMsg('');
            }}
            className={`pb-2.5 text-sm font-medium border-b-2 transition-colors ${
              activeTab === tab.id
                ? 'border-blue-600 text-blue-600'
                : 'border-transparent text-gray-500 hover:text-gray-800'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-lg text-sm">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2.5 rounded-lg text-sm">
          {successMsg}
        </div>
      )}

      {loading ? (
        <div className="bg-white border border-gray-200 rounded-xl p-8 text-sm text-gray-500">
          Loading OTA Management...
        </div>
      ) : !isStrictOwner ? null : activeTab === 'credentials' ? (
        <div className="space-y-4">
          {showForm && (
            <form
              onSubmit={handleSaveCredential}
              className="bg-white border border-gray-200 rounded-xl p-5 space-y-4"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-gray-900">
                <KeyRound className="w-4 h-4 text-blue-600" />
                <span>{editingId ? 'Edit OTA Credential' : 'Add OTA Credential'}</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input
                  type="text"
                  required
                  placeholder="Channel Name (e.g. Booking.com)"
                  value={credForm.channel_name}
                  onChange={(e) => setCredForm({ ...credForm, channel_name: e.target.value })}
                  className="px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <input
                  type="text"
                  required
                  placeholder="Hotel ID"
                  value={credForm.hotel_id_code}
                  onChange={(e) => setCredForm({ ...credForm, hotel_id_code: e.target.value })}
                  className="px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <input
                  type="text"
                  required
                  placeholder="Username"
                  value={credForm.username}
                  onChange={(e) => setCredForm({ ...credForm, username: e.target.value })}
                  className="px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <input
                  type="text"
                  required={!editingId}
                  placeholder={editingId ? 'Password (leave blank to keep)' : 'Password'}
                  value={credForm.password}
                  onChange={(e) => setCredForm({ ...credForm, password: e.target.value })}
                  className="px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <input
                  type="url"
                  placeholder="Extranet Link (https://...)"
                  value={credForm.portal_url}
                  onChange={(e) => setCredForm({ ...credForm, portal_url: e.target.value })}
                  className="md:col-span-2 px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="px-3.5 py-1.5 text-xs font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
                >
                  {saving ? 'Saving...' : 'Save'}
                </button>
              </div>
            </form>
          )}

          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="bg-gray-50 border-b border-gray-200 text-xs uppercase tracking-wider text-gray-600">
                    <th className="px-4 py-3 text-left">#</th>
                    <th className="px-4 py-3 text-left">Channel Name</th>
                    <th className="px-4 py-3 text-left">Hotel ID</th>
                    <th className="px-4 py-3 text-left">Username</th>
                    <th className="px-4 py-3 text-left">Password</th>
                    <th className="px-4 py-3 text-left">Link</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {credentials.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-gray-500">
                        No OTA credentials added yet.
                      </td>
                    </tr>
                  ) : (
                    credentials.map((c, idx) => (
                      <tr key={c.id} className="hover:bg-gray-50/50">
                        <td className="px-4 py-3 text-gray-500">{idx + 1}</td>
                        <td className="px-4 py-3 font-medium text-gray-900">{c.channel_name}</td>
                        <td className="px-4 py-3 font-mono text-xs text-gray-700">{c.hotel_id_code}</td>
                        <td className="px-4 py-3 text-gray-700">{c.username}</td>
                        <td className="px-4 py-3 font-mono text-xs text-gray-900">{c.password}</td>
                        <td className="px-4 py-3">
                          {c.portal_url ? (
                            <a
                              href={c.portal_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                            >
                              Open <ExternalLink className="w-3 h-3" />
                            </a>
                          ) : (
                            <span className="text-xs text-gray-400">—</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => handleOpenEdit(c)}
                            className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-800"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                            Edit
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : activeTab === 'room-mapping' ? (
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
          <div className="p-4 border-b border-gray-200 flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-900">
              AIHMS Room Types → OTA Room Mapping ({defaultChannel})
            </span>
            <button
              type="button"
              onClick={handleSaveRoomMappings}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-xs uppercase tracking-wider text-gray-600">
                  <th className="px-4 py-3 text-left">AIHMS Room Type</th>
                  <th className="px-4 py-3 text-left">OTA Room ID</th>
                  <th className="px-4 py-3 text-left">OTA Room Name</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {roomTypes.map((rt) => {
                  const m =
                    roomMappings.find(
                      (x) => x.room_type_id === rt.id && x.channel_name === defaultChannel
                    ) || {};
                  return (
                    <tr key={rt.id}>
                      <td className="px-4 py-3 font-medium text-gray-900">
                        {rt.name} <span className="text-xs text-gray-500">({rt.code})</span>
                      </td>
                      <td className="px-4 py-2">
                        <input
                          type="text"
                          value={m.ota_room_id || ''}
                          onChange={(e) =>
                            updateRoomMappingField(rt.id, defaultChannel, 'ota_room_id', e.target.value)
                          }
                          placeholder="OTA Room ID"
                          className="w-full px-2.5 py-1.5 border border-gray-300 rounded text-xs"
                        />
                      </td>
                      <td className="px-4 py-2">
                        <input
                          type="text"
                          value={m.ota_room_name || ''}
                          onChange={(e) =>
                            updateRoomMappingField(rt.id, defaultChannel, 'ota_room_name', e.target.value)
                          }
                          placeholder="OTA Room Name"
                          className="w-full px-2.5 py-1.5 border border-gray-300 rounded text-xs"
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
          <div className="p-4 border-b border-gray-200 flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-900">
              AIHMS Rate Plans → OTA Rate Plan Mapping ({defaultChannel})
            </span>
            <button
              type="button"
              onClick={handleSaveRatePlanMappings}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-xs uppercase tracking-wider text-gray-600">
                  <th className="px-4 py-3 text-left">AIHMS Rate Plan</th>
                  <th className="px-4 py-3 text-left">OTA Rate Plan ID</th>
                  <th className="px-4 py-3 text-left">OTA Rate Plan Name</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {ratePlans.map((rp) => {
                  const m =
                    ratePlanMappings.find(
                      (x) => x.rate_plan_id === rp.id && x.channel_name === defaultChannel
                    ) || {};
                  return (
                    <tr key={rp.id}>
                      <td className="px-4 py-3 font-medium text-gray-900">
                        {rp.name} <span className="text-xs text-gray-500">({rp.code})</span>
                      </td>
                      <td className="px-4 py-2">
                        <input
                          type="text"
                          value={m.ota_rate_plan_id || ''}
                          onChange={(e) =>
                            updateRatePlanMappingField(
                              rp.id,
                              defaultChannel,
                              'ota_rate_plan_id',
                              e.target.value
                            )
                          }
                          placeholder="OTA Rate Plan ID"
                          className="w-full px-2.5 py-1.5 border border-gray-300 rounded text-xs"
                        />
                      </td>
                      <td className="px-4 py-2">
                        <input
                          type="text"
                          value={m.ota_rate_plan_name || ''}
                          onChange={(e) =>
                            updateRatePlanMappingField(
                              rp.id,
                              defaultChannel,
                              'ota_rate_plan_name',
                              e.target.value
                            )
                          }
                          placeholder="OTA Rate Plan Name"
                          className="w-full px-2.5 py-1.5 border border-gray-300 rounded text-xs"
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
