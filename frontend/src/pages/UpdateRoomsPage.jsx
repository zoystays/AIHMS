import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useOutletContext, useSearchParams } from 'react-router-dom';
import { BedDouble, Building2, Calendar, CheckCircle2, AlertTriangle, Save } from 'lucide-react';
import { adminApi } from '../services/api';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export default function UpdateRoomsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const [searchParams, setSearchParams] = useSearchParams();
  const urlPropId = searchParams.get('property_id') || '';
  const [hotels, setHotels] = useState([]);
  const [propertyId, setPropertyId] = useState(urlPropId);
  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saveResult, setSaveResult] = useState(null);
  const requestSeqRef = useRef(0);

  useEffect(() => {
    let cancelled = false;
    adminApi
      .getHotels({ page: 1, pageSize: 100 })
      .then((res) => {
        if (cancelled) return;
        const list = res?.hotels || [];
        setHotels(list);
        if (list.length > 0) {
          const validUrlId =
            urlPropId && list.some((h) => String(h.hotel_id) === urlPropId)
              ? urlPropId
              : '';
          const resolvedId = validUrlId || String(list[0].hotel_id);
          setPropertyId(resolvedId);
          if (resolvedId !== urlPropId) {
            setSearchParams({ property_id: resolvedId }, { replace: true });
          }
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err?.message || 'Failed to load properties.');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [urlPropId, setSearchParams]);

  const loadInventory = useCallback(async (propId, dateStr) => {
    if (!propId) return;
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.getRoomsInventory({
        propertyId: propId,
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
    if (propertyId) {
      loadInventory(propertyId, startDate);
    }
  }, [propertyId, startDate, loadInventory]);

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
      const res = await adminApi.saveRoomsInventory({
        propertyId,
        updates,
      });
      setSaveResult({
        message: res?.message || 'Availability updated.',
        aiosell: res?.aiosell_sync || null,
      });
      await loadInventory(propertyId, startDate);
    } catch (err) {
      setError(err?.message || 'Failed to update room inventory.');
    } finally {
      setSaving(false);
    }
  };

  const dates = grid?.dates || [];
  const syncWarning =
    saveResult?.aiosell &&
    !saveResult.aiosell.pushed &&
    !saveResult.aiosell.skipped;

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Update Rooms</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Daily room availability management and channel sync across properties
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {hotels.length > 0 && (
            <div className="relative">
              <Building2 className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <select
                value={propertyId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setSaveResult(null);
                  setPropertyId(nextId);
                  setSearchParams({ property_id: nextId }, { replace: true });
                }}
                aria-label="Select property for room inventory"
                className="pl-8 pr-7 py-2 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#0E63C6] cursor-pointer"
              >
                {hotels.map((h) => (
                  <option key={h.hotel_id} value={h.hotel_id}>
                    {h.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="relative">
            <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="date"
              value={startDate}
              onChange={(e) => {
                if (e.target.value) {
                  setSaveResult(null);
                  setStartDate(e.target.value);
                }
              }}
              aria-label="Start date"
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#0E63C6]"
            />
          </div>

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
                ? `Save Inventory (${dirtyCount})`
                : 'Save Inventory'}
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
        <div
          className={`rounded-lg border px-4 py-2.5 text-xs font-medium flex items-center gap-2 ${
            syncWarning
              ? 'bg-amber-50 border-amber-200 text-amber-800'
              : 'bg-emerald-50 border-emerald-200 text-emerald-700'
          }`}
        >
          {syncWarning ? (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          ) : (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          )}
          <span>{saveResult.message}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[760px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Room Category</th>
                <th className="py-3 px-4">Total</th>
                {dates.map((d) => (
                  <th key={d} className="py-3 px-3 text-center">
                    {d}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={2 + Math.max(dates.length, 1)} className="py-10 text-center text-sm text-slate-500">
                    Loading room inventory...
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
                filteredRooms.map((rt) => (
                  <tr key={rt.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900">{rt.name}</div>
                      <div className="font-mono text-[11px] text-slate-400">{rt.id}</div>
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-slate-700">
                      {rt.total_rooms} units
                    </td>
                    {dates.map((d) => {
                      const key = `${rt.id}|${d}`;
                      const currentVal =
                        key in edits ? edits[key] : (grid?.inventory?.[key] ?? rt.total_rooms);
                      const isDirty = key in edits;
                      return (
                        <td key={key} className="py-2.5 px-2 text-center">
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
                            className={`w-16 px-2 py-1.5 text-center rounded-lg border text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 ${
                              isDirty
                                ? 'border-[#0E63C6] bg-blue-50/60 text-[#0E63C6]'
                                : 'border-slate-200 bg-white text-slate-800'
                            }`}
                          />
                        </td>
                      );
                    })}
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
