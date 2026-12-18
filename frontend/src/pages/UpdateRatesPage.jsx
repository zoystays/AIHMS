import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { IndianRupee, CheckCircle2, Save } from 'lucide-react';
import { adminApi } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { TableSkeleton } from '../components/common/Skeleton';
import BookingCalendarPicker from '../components/common/BookingCalendarPicker';

function parseMealAndOccupancy(rp) {
  const rawId = (rp.id || '').trim();
  const rawLabel = (rp.label || '').trim();

  let mealPlan = '';
  let occupancy = '';

  if (rawId.includes('-')) {
    const firstDash = rawId.indexOf('-');
    const lastDash = rawId.lastIndexOf('-');
    mealPlan = rawId.slice(0, firstDash).toUpperCase();
    occupancy = rawId.slice(lastDash + 1).toUpperCase();
  }

  if (!occupancy && rawLabel.includes(',')) {
    const commaIdx = rawLabel.lastIndexOf(',');
    occupancy = rawLabel.slice(commaIdx + 1).trim().toUpperCase();
    if (!mealPlan) {
      const beforeComma = rawLabel.slice(0, commaIdx).trim();
      const parts = beforeComma.split(/\s+/);
      mealPlan = (parts[parts.length - 1] || '').toUpperCase();
    }
  }

  return {
    mealPlan: mealPlan || rawId.toUpperCase() || 'PLAN',
    occupancy: occupancy || rawLabel || rawId,
  };
}
function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export default function UpdateRatesPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const { hotelAccess, selectedPropertyId, user } = useAuth();
  const activePropertyId = hotelAccess?.property_id ?? selectedPropertyId ?? user?.property_id ?? null;
  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState('');
  const [publishResult, setPublishResult] = useState(null);
  const requestSeqRef = useRef(0);

  const loadRates = useCallback(async (dateStr) => {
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
      setEdits({});
    } catch (err) {
      if (reqId !== requestSeqRef.current) return;
      setGrid(null);
      setError(err?.message || 'Failed to load room rates.');
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadRates(startDate);
  }, [startDate, activePropertyId, loadRates]);

  const groupedRows = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const flatRows = [];
    const roomGroups = [];

    for (const rt of grid?.room_types || []) {
      const mealMap = new Map();
      for (const rp of rt.rates || []) {
        const { mealPlan, occupancy } = parseMealAndOccupancy(rp);
        if (
          !q ||
          rt.name.toLowerCase().includes(q) ||
          rt.id.toLowerCase().includes(q) ||
          rp.label.toLowerCase().includes(q) ||
          rp.id.toLowerCase().includes(q) ||
          mealPlan.toLowerCase().includes(q) ||
          occupancy.toLowerCase().includes(q)
        ) {
          const item = {
            roomCode: rt.id,
            roomName: rt.name,
            planCode: rp.id,
            planLabel: rp.label,
            mealPlan,
            occupancy,
            baseRate: rp.base,
          };
          if (!mealMap.has(mealPlan)) {
            mealMap.set(mealPlan, []);
          }
          mealMap.get(mealPlan).push(item);
        }
      }

      const mealEntries = Array.from(mealMap.entries());
      const roomRowSpan = mealEntries.reduce((sum, [, items]) => sum + items.length, 0);
      if (roomRowSpan === 0) continue;

      const roomGroupIndex = roomGroups.length;
      roomGroups.push(rt.id);

      let roomRendered = false;
      mealEntries.forEach(([mealPlan, items], mealGroupIdx) => {
        items.forEach((item, idx) => {
          const isNewRoomGroup = !roomRendered && roomGroupIndex > 0;
          const isNewMealGroup = (idx === 0 && mealGroupIdx > 0) || isNewRoomGroup;
          flatRows.push({
            ...item,
            roomRowSpan: !roomRendered ? roomRowSpan : 0,
            mealRowSpan: idx === 0 ? items.length : 0,
            isNewRoomGroup,
            isNewMealGroup,
            mealPlan,
          });
          roomRendered = true;
        });
      });
    }

    return flatRows;
  }, [grid, searchQuery]);

  const dirtyCount = Object.keys(edits).length;

  const handleCellChange = (roomCode, planCode, dateIso, baseRate, rawVal) => {
    setPublishResult(null);
    setError('');
    const roomRows = groupedRows.filter((row) => row.roomCode === roomCode);
    const isFirstRowOfRoom = roomRows.length > 0 && roomRows[0].planCode === planCode;
    const targetRows = isFirstRowOfRoom
      ? roomRows
      : [{ roomCode, planCode, baseRate }];

    if (rawVal === '') {
      setEdits((prev) => {
        const next = { ...prev };
        for (const row of targetRows) {
          next[`${row.roomCode}|${row.planCode}|${dateIso}`] = '';
        }
        return next;
      });
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > 10000000) {
      setError(`Rate for ${planCode} on ${dateIso} must be an integer between 0 and 10,000,000.`);
      return;
    }
    setEdits((prev) => {
      const next = { ...prev };
      for (const row of targetRows) {
        const rowKey = `${row.roomCode}|${row.planCode}|${dateIso}`;
        const orig =
          grid?.rates?.[`${row.roomCode}|${row.planCode}|${dateIso}`] ??
          grid?.rates?.[`${row.planCode}|${dateIso}`] ??
          row.baseRate;
        if (num === orig) {
          delete next[rowKey];
        } else {
          next[rowKey] = num;
        }
      }
      return next;
    });
  };

  const handlePublish = async () => {
    setError('');
    setPublishResult(null);
    if (!startDate) {
      setError('Please select a valid start date.');
      return;
    }

    const updates = [];
    for (const [editKey, val] of Object.entries(edits)) {
      const [roomCode, planCode, stayDate] = editKey.split('|');
      const num = Number(val);
      if (val === '' || !Number.isInteger(num) || num < 0 || num > 10000000) {
        setError(`Invalid rate for ${planCode} on ${stayDate}. Must be 0–10,000,000.`);
        return;
      }
      updates.push({
        room_type_id: roomCode,
        rate_plan_id: planCode,
        stay_date: stayDate,
        rate: num,
      });
    }

    if (updates.length === 0) return;

    setPublishing(true);
    try {
      await adminApi.publishRates({
        updates,
      });
      setPublishResult({
        message: 'Published',
      });
      await loadRates(startDate);
    } catch (err) {
      setError(err?.message || 'Failed to publish rates.');
    } finally {
      setPublishing(false);
    }
  };

  const dates = grid?.dates || [];

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Update Rates</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {grid?.property?.name || hotelAccess?.property_name
              ? `${grid?.property?.name || hotelAccess?.property_name} · Daily rate management and Aiosell channel publishing`
              : 'Daily rate management and Aiosell channel publishing'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <BookingCalendarPicker
            value={startDate}
            onChange={(nextDate) => {
              if (nextDate) {
                setPublishResult(null);
                setStartDate(nextDate);
              }
            }}
            ariaLabel="Rate window start date"
          />

          <button
            type="button"
            disabled={publishing || dirtyCount === 0}
            onClick={handlePublish}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            {publishing
              ? 'Publishing...'
              : dirtyCount > 0
                ? `Publish Rates (${dirtyCount})`
                : 'Publish Rates'}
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

      {publishResult && (
        <div className="rounded-lg border px-4 py-2.5 text-xs font-medium flex items-center gap-2 bg-emerald-50 border-emerald-200 text-emerald-700">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{publishResult.message}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[920px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4 border-r border-slate-200">Room Type</th>
                <th className="py-3 px-4 border-r border-slate-200">Meal Plan</th>
                <th className="py-3 px-4 border-r border-slate-200">Occupancy</th>
                <th className="py-3 px-4 text-right">Base (INR)</th>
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
                  <td colSpan={4 + Math.max(dates.length, 1)} className="p-0">
                    <TableSkeleton rows={6} cols={Math.min(10, 4 + Math.max(dates.length, 1))} />
                  </td>
                </tr>
              ) : groupedRows.length === 0 ? (
                <tr>
                  <td colSpan={4 + Math.max(dates.length, 1)} className="py-10 text-center text-sm text-slate-500">
                    <IndianRupee className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No rate plans found for this property.
                  </td>
                </tr>
              ) : (
                groupedRows.map((rp) => (
                  <tr
                    key={`${rp.roomCode}-${rp.planCode}`}
                    className={`hover:bg-slate-50/70 transition-colors ${
                      rp.isNewMealGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                    }`}
                  >
                    {rp.roomRowSpan > 0 && (
                      <td
                        rowSpan={rp.roomRowSpan}
                        className={`py-3.5 px-4 align-middle bg-white border-r border-slate-200 ${
                          rp.isNewRoomGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                        }`}
                      >
                        <div className="font-semibold text-slate-900">{rp.roomName}</div>
                        <div className="text-[11px] text-slate-500 mt-0.5">{rp.roomCode}</div>
                      </td>
                    )}
                    {rp.mealRowSpan > 0 && (
                      <td
                        rowSpan={rp.mealRowSpan}
                        className={`py-3.5 px-4 align-middle bg-slate-50/40 border-r border-slate-200 font-semibold text-slate-800 ${
                          rp.isNewMealGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                        }`}
                      >
                        {rp.mealPlan}
                      </td>
                    )}
                    <td
                      className={`py-3.5 px-4 border-r border-slate-200 font-medium text-slate-700 ${
                        rp.isNewMealGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                      }`}
                    >
                      {rp.occupancy}
                    </td>
                    <td
                      className={`py-3.5 px-4 text-right font-semibold text-slate-700 ${
                        rp.isNewMealGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                      }`}
                    >
                      ₹{Number(rp.baseRate || 0).toLocaleString('en-IN')}
                    </td>
                    {dates.map((d) => {
                      const editKey = `${rp.roomCode}|${rp.planCode}|${d}`;
                      const compositeKey = `${rp.roomCode}|${rp.planCode}|${d}`;
                      const gridKey = `${rp.planCode}|${d}`;
                      const currentVal =
                        editKey in edits
                          ? edits[editKey]
                          : (grid?.rates?.[compositeKey] ?? grid?.rates?.[gridKey] ?? rp.baseRate);
                      const isDirty = editKey in edits;
                      return (
                        <td
                          key={editKey}
                          className={`py-2.5 px-2 text-center ${
                            rp.isNewMealGroup ? '!border-t-[1.5px] !border-t-slate-400' : ''
                          }`}
                        >
                          <input
                            type="number"
                            min={0}
                            max={10000000}
                            step={1}
                            value={currentVal}
                            onChange={(e) =>
                              handleCellChange(
                                rp.roomCode,
                                rp.planCode,
                                d,
                                rp.baseRate,
                                e.target.value
                              )
                            }
                            aria-label={`${rp.planLabel} rate on ${d}`}
                            className={`w-20 px-2 py-1.5 text-center rounded-lg border text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 ${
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
