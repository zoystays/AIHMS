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

export default function UpdateRoomsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const { hotelAccess, selectedPropertyId, user } = useAuth();
  const activePropertyId = hotelAccess?.property_id ?? selectedPropertyId ?? user?.property_id ?? null;
  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saveResult, setSaveResult] = useState(null);
  const requestSeqRef = useRef(0);

  const loadInventory = useCallback(async (dateStr) => {
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.getRoomsInventory({
        startDate: dateStr,
        days: 7,
      });
      if (reqId !== requestSeqRef.current) return;
      setGrid(data);
      setEdits({});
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

  const filteredRooms = useMemo(() => {
    const rooms = grid?.room_types || [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return rooms;
    return rooms.filter(
      (rt) => rt.name.toLowerCase().includes(q) || rt.id.toLowerCase().includes(q)
    );
  }, [grid, searchQuery]);

  const dirtyCount = Object.keys(edits).length;

  const handleCellChange = (roomCode, dateIso, totalRooms, rawVal) => {
    setSaveResult(null);
    setError('');
    const key = `${roomCode}|${dateIso}`;
    if (rawVal === '') {
      setEdits((prev) => ({ ...prev, [key]: '' }));
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > totalRooms) {
      setError(`Available rooms for ${roomCode} on ${dateIso} must be between 0 and ${totalRooms}.`);
      return;
    }
    const orig = grid?.inventory?.[key];
    setEdits((prev) => {
      const next = { ...prev };
      if (num === orig) {
        delete next[key];
      } else {
        next[key] = num;
      }
      return next;
    });
  };

  const handleSave = async () => {
    setError('');
    setSaveResult(null);

    const updates = [];
    for (const [key, val] of Object.entries(edits)) {
      const [roomCode, stayDate] = key.split('|');
      const rt = (grid?.room_types || []).find((r) => r.id === roomCode);
      const maxRooms = rt ? rt.total_rooms : 9999;
      if (val === '' || !Number.isInteger(Number(val)) || Number(val) < 0 || Number(val) > maxRooms) {
        setError(`Invalid availability value for ${roomCode} on ${stayDate}. Must be 0–${maxRooms}.`);
        return;
      }
      updates.push({
        room_type_id: roomCode,
        stay_date: stayDate,
        available_rooms: Number(val),
      });
    }

    if (updates.length === 0) return;

    setSaving(true);
    try {
      await adminApi.saveRoomsInventory({
        updates,
      });
      setSaveResult({
        message: 'Published',
      });
      await loadInventory(startDate);
    } catch (err) {
      setError(err?.message || 'Failed to update room inventory.');
    } finally {
      setSaving(false);
    }
  };

  const dates = grid?.dates || [];

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Update Rooms</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {hotelAccess?.property_name
              ? `${hotelAccess.property_name} · Daily room availability management and channel sync`
              : 'Daily room availability management and channel sync'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setSaveResult(null);
              setStartDate((prev) => shiftIsoDate(prev, -7));
            }}
            aria-label="Previous 7 days"
            className="p-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>

          <BookingCalendarPicker
            value={startDate}
            onChange={(nextDate) => {
              if (nextDate) {
                setSaveResult(null);
                setStartDate(nextDate);
              }
            }}
            ariaLabel="Start date"
          />

          <button
            type="button"
            onClick={() => {
              setSaveResult(null);
              setStartDate((prev) => shiftIsoDate(prev, 7));
            }}
            aria-label="Next 7 days"
            className="p-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 cursor-pointer"
          >
            <ChevronRight className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => {
              setEdits({});
              setError('');
              setSaveResult(null);
              setStartDate(todayIso());
            }}
            className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset</span>
          </button>

          <button
            type="button"
            disabled={saving || dirtyCount === 0}
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            {saving
              ? 'Saving...'
              : dirtyCount > 0
                ? `Save (${dirtyCount})`
                : 'Save'}
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700"
        >
          {error}
        </div>
      )}

      {saveResult && (
        <div className="rounded-lg border px-4 py-2.5 text-xs font-medium flex items-center gap-2 bg-emerald-50 border-emerald-200 text-emerald-700">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{saveResult.message}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-3.5">Room</th>
                <th className="py-3 px-3">Total</th>
                {dates.map((d) => {
                  const hdr = formatDateCol(d);
                  return (
                    <th key={d} className="py-2.5 px-2 text-center bg-[#F8FAFC]">
                      <div className="text-[10px] font-semibold text-slate-500">{hdr.weekday}</div>
                      <div className="text-[13px] font-bold text-slate-900 leading-tight">{hdr.dayNum}</div>
                      <div className="text-[10px] font-medium text-slate-500">{hdr.monthShort}</div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={2 + Math.max(dates.length, 1)} className="p-0">
                    <TableSkeleton rows={5} cols={Math.min(9, 2 + Math.max(dates.length, 1))} />
                  </td>
                </tr>
              ) : filteredRooms.length === 0 ? (
                <tr>
                  <td colSpan={2 + Math.max(dates.length, 1)} className="py-10 text-center text-sm text-slate-500">
                    <BedDouble className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No room categories found for this property.
                  </td>
                </tr>
              ) : (
                <>
                  {filteredRooms.map((rt) => (
                    <tr key={rt.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 px-3.5">
                        <div className="font-semibold text-slate-900">{rt.name}</div>
                        <div className="font-mono text-[11px] text-slate-400">{rt.id}</div>
                      </td>
                      <td className="py-3 px-3 font-semibold text-slate-700 whitespace-nowrap">
                        {rt.total_rooms} units
                      </td>
                      {dates.map((d) => {
                        const key = `${rt.id}|${d}`;
                        const currentVal =
                          key in edits ? edits[key] : (grid?.inventory?.[key] ?? rt.total_rooms);
                        const isDirty = key in edits;
                        return (
                          <td key={key} className="py-2.5 px-1.5 text-center bg-white">
                            <input
                              type="number"
                              min={0}
                              max={rt.total_rooms}
                              step={1}
                              value={currentVal}
                              onChange={(e) =>
                                handleCellChange(rt.id, d, rt.total_rooms, e.target.value)
                              }
                              aria-label={`${rt.name} availability on ${d}`}
                              className={`w-14 px-1.5 py-1.5 text-center rounded-lg border text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 ${
                                isDirty
                                  ? 'border-[#0E63C6] bg-blue-50/60 text-[#0E63C6]'
                                  : 'border-slate-200 bg-white text-slate-800'
                              }`}
                            />
                          </td>
                        );
                      })}
                    </tr>
                  ))}

                  <tr className="bg-slate-50/80 border-t border-slate-200">
                    <td colSpan={2} className="py-2.5 px-3.5 font-semibold text-slate-800">
                      Total Available Rooms
                    </td>
                    {dates.map((d) => {
                      const summaryAvail = grid?.daily_summary?.[d]?.total_available_rooms;
                      const computedAvail =
                        summaryAvail !== undefined
                          ? summaryAvail
                          : (grid?.room_types || []).reduce(
                              (sum, rt) => sum + Number(grid?.inventory?.[`${rt.id}|${d}`] ?? rt.total_rooms ?? 0),
                              0
                            );
                      return (
                        <td key={`summary-avail-${d}`} className="py-2.5 px-1.5 text-center font-bold text-slate-900">
                          {computedAvail}
                        </td>
                      );
                    })}
                  </tr>

                  <tr className="bg-[#F8FAFC] border-t border-slate-200">
                    <td colSpan={2} className="py-2.5 px-3.5 font-semibold text-slate-700">
                      Occupancy Percentage
                    </td>
                    {dates.map((d) => {
                      const pct = Number(grid?.daily_summary?.[d]?.occupancy_pct ?? 0);
                      return (
                        <td key={`summary-occ-${d}`} className="py-2.5 px-1.5 text-center font-bold text-[#0E63C6]">
                          {pct}%
                        </td>
                      );
                    })}
                  </tr>
                </>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
