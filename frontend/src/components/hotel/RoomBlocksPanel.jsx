import { useCallback, useEffect, useState } from 'react';
import { Lock, Unlock } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

export default function RoomBlocksPanel({ onChanged }) {
  const [chart, setChart] = useState(null);
  const [blocks, setBlocks] = useState([]);
  const [physicalRoomId, setPhysicalRoomId] = useState('');
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
  });
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadData = useCallback(async () => {
    try {
      const [chartRes, blocksRes] = await Promise.all([
        hotelOwnerApi.getRoomChart(startDate, 14),
        hotelOwnerApi.getRoomBlocks(),
      ]);
      setChart(chartRes);
      setBlocks(blocksRes?.blocks || blocksRes || []);
    } catch (err) {
      setError(err?.message || 'Failed to load physical rooms.');
    }
  }, [startDate]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleBlock = async (e) => {
    e.preventDefault();
    if (!physicalRoomId) {
      setError('Please select a physical room.');
      return;
    }
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await hotelOwnerApi.createRoomBlock({
        physical_room_id: Number(physicalRoomId),
        start_date: startDate,
        end_date: endDate,
        reason: reason.trim() || 'Maintenance / Blocked',
      });
      setReason('');
      setNotice('Room blocked successfully.');
      await loadData();
      onChanged?.();
    } catch (err) {
      setError(err?.message || 'Failed to block room.');
    } finally {
      setSaving(false);
    }
  };

  const handleUnblock = async (blockId) => {
    setError('');
    setNotice('');
    try {
      await hotelOwnerApi.deleteRoomBlock(blockId);
      setNotice('Room unblocked successfully.');
      await loadData();
      onChanged?.();
    } catch (err) {
      setError(err?.message || 'Failed to unblock room.');
    }
  };

  const roomTypes = chart?.room_types || [];

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 mt-6">
      <div>
        <h2 className="text-sm font-bold text-slate-900">Physical Room Block / Unblock</h2>
        <p className="text-xs text-slate-500">
          Select an actual physical room number to block or unblock for specific dates.
        </p>
      </div>

      {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">{error}</div>}
      {notice && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-3 py-2">{notice}</div>}

      <form onSubmit={handleBlock} className="grid grid-cols-1 sm:grid-cols-5 gap-2.5 items-end">
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Physical Room</label>
          <select
            value={physicalRoomId}
            onChange={(e) => setPhysicalRoomId(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded px-2.5 py-1.5 bg-white"
            required
          >
            <option value="">Select room...</option>
            {roomTypes.map((rt) =>
              (rt.physical_rooms || []).map((pr) => (
                <option key={pr.id} value={pr.id}>
                  {rt.name} — Room {pr.room_number}
                </option>
              ))
            )}
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Start Date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded px-2.5 py-1.5"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">End Date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded px-2.5 py-1.5"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Reason</label>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. Maintenance"
            className="w-full text-xs border border-slate-200 rounded px-2.5 py-1.5"
          />
        </div>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center justify-center gap-1.5 text-xs font-semibold bg-[#0E63C6] text-white px-3 py-2 rounded-lg hover:bg-[#0B52A5] disabled:opacity-50"
        >
          <Lock className="w-3.5 h-3.5" /> {saving ? 'Blocking...' : 'Block Room'}
        </button>
      </form>

      {Array.isArray(blocks) && blocks.length > 0 && (
        <div className="space-y-1.5 pt-2 border-t border-slate-100">
          <h3 className="text-xs font-semibold text-slate-700">Active Room Blocks</h3>
          <div className="space-y-1">
            {blocks.map((b) => (
              <div key={b.id} className="text-xs flex items-center justify-between bg-slate-50 border border-slate-200 rounded px-3 py-2">
                <span>
                  <strong>Room {b.room_number || b.physical_room_id}</strong> ({b.start_date} → {b.end_date}) — {b.reason || 'Blocked'}
                </span>
                <button
                  type="button"
                  onClick={() => handleUnblock(b.id)}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:text-emerald-900 px-2 py-1 border border-emerald-200 rounded bg-white"
                >
                  <Unlock className="w-3 h-3" /> Unblock
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
