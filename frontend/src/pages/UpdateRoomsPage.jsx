import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { BedDouble, CheckCircle2, ChevronLeft, ChevronRight, RotateCcw, Save } from 'lucide-react';
import { adminApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { TableSkeleton } from '../components/common/Skeleton';
import BookingCalendarPicker from '../components/common/BookingCalendarPicker';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function shiftIsoDate(iso, deltaDays) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec((iso || '').trim());
  if (!match) return todayIso();
  const d = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  d.setDate(d.getDate() + deltaDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function formatDateCol(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec((iso || '').trim());
  if (!match) return { weekday: '', dayNum: iso, monthShort: '' };
  const d = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return {
    weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
    dayNum: match[3],
    monthShort: d.toLocaleDateString('en-US', { month: 'short' }),
  };
}

function getAvailabilityTone(available, total) {
  const availNum = Number.isFinite(Number(available)) ? Number(available) : 0;
  const totalNum = Number.isFinite(Number(total)) ? Number(total) : 0;
  if (availNum <= 0) {
    return {
      bg: 'bg-red-500 hover:bg-red-600 border-red-600',
      text: 'text-white',
      label: 'Sold Out',
    };
  }
  if (totalNum > 0 && availNum < totalNum) {
    return {
      bg: 'bg-yellow-400 hover:bg-yellow-500 border-yellow-500',
      text: 'text-gray-900',
      label: 'Medium',
    };
  }
  if (totalNum > 0 && availNum >= totalNum) {
    return {
      bg: 'bg-emerald-500 hover:bg-emerald-600 border-emerald-600',
      text: 'text-white',
      label: 'Full',
    };
  }
  return {
    bg: 'bg-yellow-400 hover:bg-yellow-500 border-yellow-500',
    text: 'text-gray-900',
    label: 'Medium',
  };
}

export default function UpdateRoomsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const { hotelAccess, selectedPropertyId, user } = useAuth();
  const activePropertyId = hotelAccess?.property_id ?? selectedPropertyId ?? user?.property_id ?? null;

  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Temporary multi-cell editing state: { [`${roomCode}|${dateIso}`]: { roomCode, roomName, dateIso, value, maxAllowed } }
  const [pendingEdits, setPendingEdits] = useState({});
  const [activeCellKey, setActiveCellKey] = useState(null);
  const [saving, setSaving] = useState(false);
  const requestSeqRef = useRef(0);

  const loadInventory = useCallback(async (dateStr) => {
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.getRatesGrid({
        startDate: dateStr,
        days: 7,
      });
      if (reqId !== requestSeqRef.current) return;
      setGrid(data);
      setPendingEdits({});
      setActiveCellKey(null);
    } catch (err) {
      if (reqId !== requestSeqRef.current) return;
      setGrid(null);
      setError(err?.message || 'Failed to load room inventory.');
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadInventory(startDate);
  }, [startDate, activePropertyId, loadInventory]);

  const dates = useMemo(() => grid?.dates || [], [grid]);

  const filteredRooms = useMemo(() => {
    const rooms = (grid?.room_types || []).map((rt) => {
      const availByDate = {};
      for (const day of rt.availability || []) {
        availByDate[day.date] = day;
      }
      return { ...rt, availByDate };
    });
    const q = searchQuery.trim().toLowerCase();
    if (!q) return rooms;
    return rooms.filter(
      (rt) =>
        (rt.name || '').toLowerCase().includes(q) ||
        (rt.code || '').toLowerCase().includes(q) ||
        String(rt.id || '').toLowerCase().includes(q)
    );
  }, [grid, searchQuery]);

  const summaryByDate = useMemo(() => {
    const map = {};
    for (const d of dates) {
      let totalAvailable = 0;
      let totalBooked = 0;
      let totalBlocked = 0;
      let totalCapacity = 0;
      for (const rt of filteredRooms) {
        const cell = rt.availByDate?.[d] || {};
        const cap = Number(cell.total_rooms ?? rt.total_rooms ?? 0);
        const booked = Number(cell.sold_rooms ?? 0);
        const blocked = Number(cell.blocked_rooms ?? 0);
        const avail = Number(cell.available_rooms ?? Math.max(0, cap - booked - blocked));
        totalCapacity += cap;
        totalBooked += booked;
        totalBlocked += blocked;
        totalAvailable += Math.max(0, avail);
      }
      const occupancyPct =
        totalCapacity > 0
          ? Math.min(
              100,
              Math.max(0, Math.round(((totalBooked + totalBlocked) / totalCapacity) * 100))
            )
          : 0;
      map[d] = { totalAvailable, occupancyPct };
    }
    return map;
  }, [dates, filteredRooms]);

  const pendingCount = Object.keys(pendingEdits).length;

  const handleCellEditChange = (rt, dateIso, cell, rawVal) => {
    const total = Number(cell.total_rooms ?? rt.total_rooms ?? 0);
    const booked = Number(cell.sold_rooms ?? 0);
    const blocked = Number(cell.blocked_rooms ?? 0);
    const origAvail = Number(cell.available_rooms ?? Math.max(0, total - booked - blocked));
    const maxAllowed = Math.max(0, total - booked);
    const key = `${rt.id}|${dateIso}`;
    setError('');
    setSuccessMsg('');

    if (rawVal === String(origAvail)) {
      setPendingEdits((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
      return;
    }

    setPendingEdits((prev) => ({
      ...prev,
      [key]: {
        roomCode: rt.id,
        roomName: rt.name,
        dateIso,
        value: rawVal,
        maxAllowed,
      },
    }));
  };

  const handleCancelChanges = () => {
    setPendingEdits({});
    setActiveCellKey(null);
    setError('');
    setSuccessMsg('');
  };

  const handleSaveChanges = async () => {
    if (pendingCount === 0 || saving) return;
    const updates = [];
    for (const item of Object.values(pendingEdits)) {
      const num = Number(item.value);
      if (item.value === '' || !Number.isInteger(num) || num < 0 || num > item.maxAllowed) {
        setError(
          `Available rooms for ${item.roomName} on ${item.dateIso} must be between 0 and ${item.maxAllowed}.`
        );
        return;
      }
      updates.push({
        room_type_id: item.roomCode,
        stay_date: item.dateIso,
        available_rooms: num,
      });
    }

    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      await adminApi.saveRoomsInventory({ updates });
      const data = await adminApi.getRatesGrid({
        startDate,
        days: 7,
      });
      setGrid(data);
      setPendingEdits({});
      setActiveCellKey(null);
      setSuccessMsg(`Saved ${updates.length} inventory update(s) successfully.`);
    } catch (err) {
      setError(err?.message || 'Failed to save inventory changes. Your unsaved edits are preserved.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <BedDouble className="w-5 h-5 text-blue-600" />
            <span>Update Rooms – Inventory Calendar</span>
          </h1>
          <p className="text-xs text-gray-500 mt-0.5">
            Click any <span className="font-medium text-gray-700">AVAILABLE</span> cell to block or unblock rooms. Booked inventory is protected.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {pendingCount > 0 && (
            <button
              type="button"
              onClick={handleCancelChanges}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Cancel Changes
            </button>
          )}
          <button
            type="button"
            onClick={handleSaveChanges}
            disabled={pendingCount === 0 || saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? 'Saving...' : `Save${pendingCount > 0 ? ` (${pendingCount})` : ''}`}
          </button>
          <div className="flex items-center gap-1 bg-white border border-gray-200 rounded-lg p-1">
            <button
              type="button"
              onClick={() => setStartDate((prev) => shiftIsoDate(prev, -7))}
              className="p-1.5 rounded hover:bg-gray-100 text-gray-600"
              title="Previous Week"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setStartDate((prev) => shiftIsoDate(prev, -1))}
              className="px-2 py-1 text-xs font-medium rounded hover:bg-gray-100 text-gray-700"
              title="Previous Day"
            >
              -1d
            </button>
            <BookingCalendarPicker
              value={startDate}
              onChange={(val) => val && setStartDate(val)}
            />
            <button
              type="button"
              onClick={() => setStartDate((prev) => shiftIsoDate(prev, 1))}
              className="px-2 py-1 text-xs font-medium rounded hover:bg-gray-100 text-gray-700"
              title="Next Day"
            >
              +1d
            </button>
            <button
              type="button"
              onClick={() => setStartDate((prev) => shiftIsoDate(prev, 7))}
              className="p-1.5 rounded hover:bg-gray-100 text-gray-600"
              title="Next Week"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-lg text-sm">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2.5 rounded-lg text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {loading ? (
        <TableSkeleton rows={6} cols={8} />
      ) : filteredRooms.length === 0 ? (
        <div className="bg-white border border-gray-200 rounded-xl p-8 text-center text-sm text-gray-500">
          No room categories found for this property.
        </div>
      ) : (
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-xs uppercase tracking-wider text-gray-600">
                  <th className="sticky left-0 z-10 bg-gray-50 text-left px-4 py-3 font-semibold border-r border-gray-200 min-w-[200px]">
                    Room Category
                  </th>
                  <th className="sticky left-[200px] z-10 bg-gray-50 text-left px-3 py-3 font-semibold border-r border-gray-200 min-w-[110px]">
                    Type
                  </th>
                  {dates.map((d) => {
                    const hdr = formatDateCol(d);
                    return (
                      <th key={d} className="px-3 py-2.5 text-center font-semibold border-r border-gray-100 min-w-[96px]">
                        <div className="text-[11px] font-medium text-gray-500">{hdr.weekday}</div>
                        <div className="text-sm font-bold text-gray-900">
                          {hdr.dayNum} {hdr.monthShort}
                        </div>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {filteredRooms.map((rt) => {
                  const capacity = Number(rt.total_rooms ?? 0);
                  return (
                    <>
                      <tr key={`${rt.id}-avail`} className="hover:bg-gray-50/40">
                        <td
                          rowSpan={3}
                          className="sticky left-0 z-10 bg-white px-4 py-3 font-semibold text-gray-900 border-r border-gray-200 align-top"
                        >
                          <div>{rt.name}</div>
                          <div className="text-xs font-normal text-gray-500 mt-0.5">
                            Capacity: {capacity}
                          </div>
                        </td>
                        <td className="sticky left-[200px] z-10 bg-white px-3 py-2 text-xs font-semibold text-emerald-700 border-r border-gray-200">
                          AVAILABLE
                        </td>
                        {dates.map((d) => {
                          const cell = rt.availByDate?.[d] || {};
                          const total = Number(cell.total_rooms ?? capacity);
                          const booked = Number(cell.sold_rooms ?? 0);
                          const blocked = Number(cell.blocked_rooms ?? 0);
                          const origAvail = Number(cell.available_rooms ?? Math.max(0, total - booked - blocked));
                          const cellKey = `${rt.id}|${d}`;
                          const pending = pendingEdits[cellKey];
                          const displayAvail = pending ? Number(pending.value || 0) : origAvail;
                          const tone = getAvailabilityTone(displayAvail, total);
                          const isEditing = activeCellKey === cellKey;
                          const maxAllowed = Math.max(0, total - booked);
                          return (
                            <td key={`${rt.id}-${d}-avail`} className="p-1.5 border-r border-gray-100 text-center">
                              {isEditing ? (
                                <input
                                  type="number"
                                  min={0}
                                  max={maxAllowed}
                                  value={pending ? pending.value : String(origAvail)}
                                  onChange={(e) => handleCellEditChange(rt, d, cell, e.target.value)}
                                  onBlur={() => setActiveCellKey(null)}
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter' || e.key === 'Escape') {
                                      e.preventDefault();
                                      setActiveCellKey(null);
                                    }
                                  }}
                                  autoFocus
                                  className="w-16 px-1.5 py-1.5 text-center text-sm font-bold border-2 border-blue-500 rounded-lg bg-white text-gray-900 focus:outline-none"
                                />
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => setActiveCellKey(cellKey)}
                                  className={`w-full py-1.5 px-2 rounded-lg border text-center transition-colors cursor-pointer ${tone.bg} ${tone.text} ${
                                    pending ? 'ring-2 ring-blue-500' : ''
                                  }`}
                                  title={`Click to edit available rooms (${tone.label})`}
                                >
                                  <div className="text-sm font-bold leading-tight">
                                    {pending ? pending.value : origAvail}
                                  </div>
                                  <div className="text-[10px] font-medium uppercase tracking-wide opacity-80">
                                    {pending ? 'Edited' : tone.label}
                                  </div>
                                </button>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                      <tr key={`${rt.id}-booked`} className="bg-gray-50/30">
                        <td className="sticky left-[200px] z-10 bg-gray-50/80 px-3 py-2 text-xs font-semibold text-blue-700 border-r border-gray-200">
                          BOOKED
                        </td>
                        {dates.map((d) => {
                          const cell = rt.availByDate?.[d] || {};
                          const booked = Number(cell.sold_rooms ?? 0);
                          return (
                            <td key={`${rt.id}-${d}-booked`} className="px-3 py-2 text-center text-xs font-semibold text-blue-700 border-r border-gray-100">
                              {booked}
                            </td>
                          );
                        })}
                      </tr>
                      <tr key={`${rt.id}-blocked`} className="border-b-2 border-gray-200">
                        <td className="sticky left-[200px] z-10 bg-white px-3 py-2 text-xs font-semibold text-orange-700 border-r border-gray-200">
                          BLOCKED
                        </td>
                        {dates.map((d) => {
                          const cell = rt.availByDate?.[d] || {};
                          const blocked = Number(cell.blocked_rooms ?? 0);
                          return (
                            <td key={`${rt.id}-${d}-blocked`} className="px-3 py-2 text-center text-xs font-semibold text-orange-700 border-r border-gray-100">
                              {blocked}
                            </td>
                          );
                        })}
                      </tr>
                    </>
                  );
                })}
              </tbody>
              <tfoot className="bg-slate-50 border-t-2 border-gray-300 font-semibold text-gray-900">
                <tr>
                  <td colSpan={2} className="sticky left-0 z-10 bg-slate-50 px-4 py-2.5 text-xs uppercase tracking-wider border-r border-gray-200">
                    Available Inventory
                  </td>
                  {dates.map((d) => (
                    <td key={`sum-avail-${d}`} className="px-3 py-2.5 text-center text-sm font-bold text-gray-900 border-r border-gray-200">
                      {summaryByDate[d]?.totalAvailable ?? 0}
                    </td>
                  ))}
                </tr>
                <tr className="border-t border-gray-200">
                  <td colSpan={2} className="sticky left-0 z-10 bg-slate-50 px-4 py-2.5 text-xs uppercase tracking-wider border-r border-gray-200">
                    Occupancy %
                  </td>
                  {dates.map((d) => (
                    <td key={`sum-occ-${d}`} className="px-3 py-2.5 text-center text-sm font-bold text-blue-700 border-r border-gray-200">
                      {summaryByDate[d]?.occupancyPct ?? 0}%
                    </td>
                  ))}
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}

    </div>
  );
}
