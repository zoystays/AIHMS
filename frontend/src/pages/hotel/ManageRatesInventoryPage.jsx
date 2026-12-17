import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { BedDouble, CheckCircle2, ChevronDown, ChevronRight, Lock, RotateCcw, Save, Unlock } from 'lucide-react';
import { adminApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import BookingCalendarPicker from '../../components/common/BookingCalendarPicker';
import { TableSkeleton } from '../../components/common/Skeleton';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function formatDateHeader(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec((iso || '').trim());
  if (!match) return { weekday: '', dayNum: iso, monthShort: '', isWeekend: false };
  const d = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  const weekday = d.toLocaleDateString('en-US', { weekday: 'short' });
  const monthShort = d.toLocaleDateString('en-US', { month: 'short' });
  const dow = d.getDay();
  return {
    weekday,
    dayNum: match[3],
    monthShort,
    isWeekend: dow === 0 || dow === 6,
  };
}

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

export default function ManageRatesInventoryPage() {
  const { hotelAccess, selectedPropertyId, user } = useAuth();
  const activePropertyId = hotelAccess?.property_id ?? selectedPropertyId ?? user?.property_id ?? null;

  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [rateEdits, setRateEdits] = useState({});
  const [invEdits, setInvEdits] = useState({});
  const [editingCell, setEditingCell] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saveMessage, setSaveMessage] = useState('');
  const [collapsedRooms, setCollapsedRooms] = useState({});
  const [unblockingKey, setUnblockingKey] = useState('');
  const requestSeqRef = useRef(0);

  const loadGrid = useCallback(async (dateStr) => {
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.getRatesGrid({
        startDate: dateStr,
        days: 14,
      });
      if (reqId !== requestSeqRef.current) return;
      setGrid(data);
      setRateEdits({});
      setInvEdits({});
      setEditingCell(null);
    } catch (err) {
      if (reqId !== requestSeqRef.current) return;
      setGrid(null);
      setError(err?.message || 'Failed to load rates and inventory.');
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadGrid(startDate);
  }, [startDate, activePropertyId, loadGrid]);

  const toggleRoom = (roomCode) => {
    setCollapsedRooms((prev) => ({ ...prev, [roomCode]: !prev[roomCode] }));
  };

  const dirtyCount = Object.keys(rateEdits).length + Object.keys(invEdits).length;

  const handleRateChange = (roomCode, planCode, dateIso, origRate, rawVal) => {
    setSaveMessage('');
    setError('');
    const editKey = `${roomCode}|${planCode}|${dateIso}`;
    if (rawVal === '') {
      setRateEdits((prev) => ({ ...prev, [editKey]: '' }));
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > 10000000) {
      setError(`Rate for ${planCode} on ${dateIso} must be an integer between 0 and 10,000,000.`);
      return;
    }
    setRateEdits((prev) => {
      const next = { ...prev };
      if (num === Number(origRate)) {
        delete next[editKey];
      } else {
        next[editKey] = num;
      }
      return next;
    });
  };

  const handleInvChange = (roomCode, dateIso, maxRooms, origAvail, rawVal) => {
    setSaveMessage('');
    setError('');
    const editKey = `${roomCode}|${dateIso}`;
    if (rawVal === '') {
      setInvEdits((prev) => ({ ...prev, [editKey]: '' }));
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > maxRooms) {
      setError(`Available rooms on ${dateIso} must be between 0 and ${maxRooms}.`);
      return;
    }
    setInvEdits((prev) => {
      const next = { ...prev };
      if (num === Number(origAvail)) {
        delete next[editKey];
      } else {
        next[editKey] = num;
      }
      return next;
    });
  };

  const handleDiscardEdits = () => {
    setRateEdits({});
    setInvEdits({});
    setEditingCell(null);
    setError('');
    setSaveMessage('');
  };

  const handleSaveAll = async () => {
    if (saving || dirtyCount === 0) return;
    setError('');
    setSaveMessage('');

    const roomMaxMap = {};
    for (const rt of grid?.room_types || []) {
      roomMaxMap[rt.id] = Number(rt.total_rooms || 0);
    }

    const invUpdates = [];
    for (const [editKey, val] of Object.entries(invEdits)) {
      const [roomCode, stayDate] = editKey.split('|');
      const num = Number(val);
      const maxRooms = roomMaxMap[roomCode] ?? 0;
      if (val === '' || !Number.isInteger(num) || num < 0 || num > maxRooms) {
        setError(`Invalid inventory for ${roomCode} on ${stayDate}. Must be 0–${maxRooms}.`);
        return;
      }
      invUpdates.push({
        room_type_id: roomCode,
        stay_date: stayDate,
        available_rooms: num,
      });
    }

    const rateUpdates = [];
    for (const [editKey, val] of Object.entries(rateEdits)) {
      const [roomCode, planCode, stayDate] = editKey.split('|');
      const num = Number(val);
      if (val === '' || !Number.isInteger(num) || num < 0 || num > 10000000) {
        setError(`Invalid rate for ${planCode} on ${stayDate}. Must be 0–10,000,000.`);
        return;
      }
      rateUpdates.push({
        room_type_id: roomCode,
        rate_plan_id: planCode,
        stay_date: stayDate,
        rate: num,
      });
    }

    setSaving(true);
    try {
      if (invUpdates.length > 0) {
        await adminApi.saveRoomsInventory({ updates: invUpdates });
      }
      if (rateUpdates.length > 0) {
        await adminApi.publishRates({ updates: rateUpdates });
      }
      setEditingCell(null);
      await loadGrid(startDate);
      setSaveMessage('Changes saved successfully.');
    } catch (err) {
      setError(err?.message || 'Failed to save changes. Previous values preserved.');
    } finally {
      setSaving(false);
    }
  };

  const handleUnblock = async (roomCode, stayDate, totalRooms) => {
    const key = `${roomCode}|${stayDate}`;
    if (unblockingKey || saving) return;
    setUnblockingKey(key);
    setError('');
    setSaveMessage('');
    try {
      await adminApi.saveRoomsInventory({
        updates: [
          {
            room_type_id: roomCode,
            stay_date: stayDate,
            available_rooms: Math.max(1, Number(totalRooms || 1)),
          },
        ],
      });
      await loadGrid(startDate);
      setSaveMessage(`Unblocked ${roomCode} on ${stayDate}.`);
    } catch (err) {
      setError(err?.message || 'Failed to unblock inventory.');
    } finally {
      setUnblockingKey('');
    }
  };

  const groupedRoomCategories = useMemo(() => {
    return (grid?.room_types || []).map((rt) => {
      const mealMap = new Map();
      for (const rp of rt.rates || []) {
        const { mealPlan, occupancy } = parseMealAndOccupancy(rp);
        if (!mealMap.has(mealPlan)) {
          mealMap.set(mealPlan, []);
        }
        mealMap.get(mealPlan).push({
          ...rp,
          mealPlan,
          occupancy,
        });
      }
      const mealGroups = Array.from(mealMap.entries()).map(([mealPlan, items]) => ({
        mealPlan,
        items,
      }));
      const totalRateRows = mealGroups.reduce((sum, g) => sum + g.items.length, 0);
      const availByDate = {};
      for (const day of rt.availability || []) {
        availByDate[day.date] = day;
      }
      return {
        ...rt,
        mealGroups,
        totalRateRows,
        availByDate,
      };
    });
  }, [grid]);

  const dates = grid?.dates || [];

  return (
    <div className="space-y-4 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Manage Rates &amp; Inventory
          </h1>
          {grid?.property?.name && (
            <p className="text-[12.5px] text-slate-500 mt-0.5">{grid.property.name}</p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <BookingCalendarPicker
            value={startDate}
            onChange={(nextDate) => {
              if (nextDate) {
                setSaveMessage('');
                setStartDate(nextDate);
              }
            }}
            ariaLabel="Calendar start date"
          />

          {dirtyCount > 0 && (
            <button
              type="button"
              disabled={saving}
              onClick={handleDiscardEdits}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-semibold transition-colors cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Cancel</span>
            </button>
          )}

          <button
            type="button"
            disabled={saving || dirtyCount === 0}
            onClick={handleSaveAll}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            <span>
              {saving
                ? 'Saving...'
                : dirtyCount > 0
                  ? `Save Changes (${dirtyCount})`
                  : 'Save Changes'}
            </span>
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

      {saveMessage && (
        <div className="rounded-lg border px-4 py-2.5 text-xs font-medium flex items-center gap-2 bg-emerald-50 border-emerald-200 text-emerald-700">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{saveMessage}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr className="border-b border-slate-300 bg-[#F4F6F9] text-[11px] font-bold text-slate-600 uppercase tracking-wider">
                <th className="sticky left-0 z-20 bg-[#F4F6F9] py-3 px-3.5 min-w-[185px] border-r border-slate-200">
                  Room Category
                </th>
                <th className="sticky left-[185px] z-20 bg-[#F4F6F9] py-3 px-3 min-w-[115px] border-r border-slate-200">
                  Meal Plan
                </th>
                <th className="sticky left-[300px] z-20 bg-[#F4F6F9] py-3 px-3 min-w-[155px] border-r border-slate-300">
                  Occupancy / Base
                </th>
                {dates.map((d) => {
                  const hdr = formatDateHeader(d);
                  return (
                    <th
                      key={d}
                      className={`py-2.5 px-2.5 text-center min-w-[92px] border-r border-slate-200 last:border-r-0 ${
                        hdr.isWeekend ? 'bg-amber-50/60 text-amber-800' : ''
                      }`}
                    >
                      <div className="text-[10px] font-semibold opacity-75">{hdr.weekday}</div>
                      <div className="text-[13px] font-bold text-slate-900 leading-tight">
                        {hdr.dayNum}
                      </div>
                      <div className="text-[10px] font-medium opacity-75">{hdr.monthShort}</div>
                    </th>
                  );
                })}
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={3 + Math.max(dates.length, 1)} className="p-0">
                    <TableSkeleton rows={6} cols={Math.min(10, 3 + Math.max(dates.length, 1))} />
                  </td>
                </tr>
              ) : groupedRoomCategories.length === 0 ? (
                <tr>
                  <td
                    colSpan={3 + Math.max(dates.length, 1)}
                    className="py-12 text-center text-sm text-slate-500"
                  >
                    <BedDouble className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No room categories or rate plans found for this property.
                  </td>
                </tr>
              ) : (
                groupedRoomCategories.map((rt, roomIdx) => {
                  const isCollapsed = Boolean(collapsedRooms[rt.id]);
                  const roomSpan = isCollapsed ? 1 : 1 + rt.totalRateRows;
                  const topBorderCls = roomIdx > 0 ? '!border-t-2 !border-t-slate-400' : '';

                  return (
                    <FragmentRoomGroup
                      key={rt.id}
                      rt={rt}
                      dates={dates}
                      gridRates={grid?.rates || {}}
                      rateEdits={rateEdits}
                      invEdits={invEdits}
                      editingCell={editingCell}
                      setEditingCell={setEditingCell}
                      onRateChange={handleRateChange}
                      onInvChange={handleInvChange}
                      isCollapsed={isCollapsed}
                      roomSpan={roomSpan}
                      topBorderCls={topBorderCls}
                      onToggle={() => toggleRoom(rt.id)}
                      onUnblock={handleUnblock}
                      unblockingKey={unblockingKey}
                    />
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function FragmentRoomGroup({
  rt,
  dates,
  gridRates,
  rateEdits,
  invEdits,
  editingCell,
  setEditingCell,
  onRateChange,
  onInvChange,
  isCollapsed,
  roomSpan,
  topBorderCls,
  onToggle,
  onUnblock,
  unblockingKey,
}) {
  return (
    <>
      {/* Inventory Row (first row of each Room Category group) */}
      <tr className={`bg-[#F8FAFC] ${topBorderCls}`}>
        <td
          rowSpan={roomSpan}
          className={`sticky left-0 z-10 bg-white align-top py-3 px-3.5 border-r border-slate-200 ${topBorderCls}`}
        >
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={!isCollapsed}
            className="w-full flex items-start justify-between gap-2 text-left cursor-pointer group"
          >
            <div>
              <div className="font-bold text-slate-900 group-hover:text-[#0E63C6] transition-colors">
                {rt.name}
              </div>
              <div className="text-[11px] font-mono text-slate-500 mt-0.5">{rt.id}</div>
              <div className="text-[11px] text-slate-400 mt-1">
                {rt.total_rooms} total room(s)
              </div>
            </div>
            <span className="mt-0.5 p-1 rounded hover:bg-slate-100 text-slate-500">
              {isCollapsed ? (
                <ChevronRight className="w-4 h-4" />
              ) : (
                <ChevronDown className="w-4 h-4" />
              )}
            </span>
          </button>
        </td>

        <td
          colSpan={2}
          className={`sticky left-[185px] z-10 bg-[#F8FAFC] py-2.5 px-3 border-r border-slate-300 ${topBorderCls}`}
        >
          <div className="font-semibold text-slate-800">Inventory</div>
          <div className="text-[11px] text-slate-500">Available / Sold</div>
        </td>

        {dates.map((d) => {
          const dayInfo = rt.availByDate[d];
          const total = Number(rt.total_rooms || 0);
          const origAvail = dayInfo ? Number(dayInfo.available_rooms) : total;
          const editKey = `${rt.id}|${d}`;
          const isDirty = editKey in invEdits;
          const cellKey = `inv|${editKey}`;
          const isEditing = editingCell === cellKey;
          const currentVal = isDirty ? invEdits[editKey] : origAvail;
          const numericAvail = currentVal === '' ? 0 : Number(currentVal);
          const sold = Math.max(0, total - numericAvail);
          const isLocked = numericAvail <= 0 && total > 0;
          const isUnblocking = unblockingKey === editKey;

          let soldColorCls = 'text-slate-400';
          if (isLocked) {
            soldColorCls = 'text-red-600 font-semibold';
          } else if (sold > 0) {
            soldColorCls = 'text-amber-600 font-semibold';
          }

          return (
            <td
              key={`${rt.id}-inv-${d}`}
              onClick={() => setEditingCell(cellKey)}
              className={`py-2 px-2 text-center border-r border-slate-200 last:border-r-0 cursor-pointer ${
                isDirty ? 'bg-blue-50/70' : isLocked ? 'bg-red-50/70' : ''
              } ${topBorderCls}`}
            >
              {isEditing || isDirty ? (
                <input
                  type="number"
                  min={0}
                  max={total}
                  step={1}
                  autoFocus={isEditing}
                  value={currentVal}
                  onChange={(e) => onInvChange(rt.id, d, total, origAvail, e.target.value)}
                  onBlur={() => setEditingCell(null)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') {
                      onInvChange(rt.id, d, total, origAvail, String(origAvail));
                      setEditingCell(null);
                    } else if (e.key === 'Enter') {
                      setEditingCell(null);
                    }
                  }}
                  aria-label={`${rt.name} available rooms on ${d}`}
                  className="w-16 px-1.5 py-1 text-center rounded-md border border-[#0E63C6] bg-white text-xs font-bold text-[#0E63C6] focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
                />
              ) : (
                <div className="font-bold text-slate-900 flex items-center justify-center gap-1 hover:text-[#0E63C6]">
                  {isLocked && <Lock className="w-3 h-3 text-red-600 shrink-0" />}
                  <span>{numericAvail}</span>
                </div>
              )}
              <div className={`text-[10.5px] mt-0.5 ${soldColorCls}`}>{sold} Sold</div>
              {isLocked && !isDirty && (
                <button
                  type="button"
                  disabled={Boolean(unblockingKey)}
                  onClick={(e) => {
                    e.stopPropagation();
                    onUnblock(rt.id, d, total);
                  }}
                  className="mt-1 inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-white border border-red-200 text-[10px] font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50 cursor-pointer"
                >
                  <Unlock className="w-2.5 h-2.5" />
                  <span>{isUnblocking ? '...' : 'Unblock'}</span>
                </button>
              )}
            </td>
          );
        })}
      </tr>

      {/* Meal Plan & Dynamic Occupancy Rate Rows */}
      {!isCollapsed &&
        rt.mealGroups.map((mealGroup) =>
          mealGroup.items.map((rp, occIdx) => {
            const isMealStart = occIdx === 0;
            const mealBorderCls = isMealStart ? '!border-t-[1.5px] !border-t-slate-400' : '';

            return (
              <tr
                key={`${rt.id}-${rp.id}`}
                className={`hover:bg-slate-50/70 transition-colors ${mealBorderCls}`}
              >
                {isMealStart && (
                  <td
                    rowSpan={mealGroup.items.length}
                    className={`sticky left-[185px] z-10 bg-slate-50/90 align-middle py-2.5 px-3 border-r border-slate-200 ${mealBorderCls}`}
                  >
                    <div className="font-bold text-slate-900">{mealGroup.mealPlan}</div>
                    <Link
                      to="/hotel/update-rates"
                      className="inline-block mt-1 text-[10px] font-bold tracking-wide text-[#0E63C6] hover:underline uppercase"
                    >
                      UPDATE RATE
                    </Link>
                  </td>
                )}

                <td
                  className={`sticky left-[300px] z-10 bg-white py-2 px-3 border-r border-slate-300 ${mealBorderCls}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800">{rp.occupancy}</span>
                    <span className="text-[11px] font-medium text-slate-500">
                      ₹{Number(rp.base || 0).toLocaleString('en-IN')}
                    </span>
                  </div>
                </td>

                {dates.map((d) => {
                  const compositeKey = `${rt.id}|${rp.id}|${d}`;
                  const gridKey = `${rp.id}|${d}`;
                  const origRate = gridRates[compositeKey] ?? gridRates[gridKey] ?? rp.base ?? 0;
                  const editKey = `${rt.id}|${rp.id}|${d}`;
                  const isDirty = editKey in rateEdits;
                  const cellKey = `rate|${editKey}`;
                  const isEditing = editingCell === cellKey;
                  const currentVal = isDirty ? rateEdits[editKey] : origRate;
                  const hdr = formatDateHeader(d);

                  return (
                    <td
                      key={`${rt.id}-${rp.id}-${d}`}
                      onClick={() => setEditingCell(cellKey)}
                      className={`py-2 px-2 text-center border-r border-slate-200 last:border-r-0 font-medium cursor-pointer ${
                        isDirty
                          ? 'bg-blue-50/70 text-[#0E63C6]'
                          : hdr.isWeekend
                            ? 'bg-amber-50/30 text-slate-800'
                            : 'text-slate-800'
                      } ${mealBorderCls}`}
                    >
                      {isEditing || isDirty ? (
                        <input
                          type="number"
                          min={0}
                          max={10000000}
                          step={1}
                          autoFocus={isEditing}
                          value={currentVal}
                          onChange={(e) =>
                            onRateChange(rt.id, rp.id, d, origRate, e.target.value)
                          }
                          onBlur={() => setEditingCell(null)}
                          onKeyDown={(e) => {
                            if (e.key === 'Escape') {
                              onRateChange(rt.id, rp.id, d, origRate, String(origRate));
                              setEditingCell(null);
                            } else if (e.key === 'Enter') {
                              setEditingCell(null);
                            }
                          }}
                          aria-label={`${rp.label || rp.id} rate on ${d}`}
                          className="w-20 px-1.5 py-1 text-center rounded-md border border-[#0E63C6] bg-white text-xs font-bold text-[#0E63C6] focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
                        />
                      ) : (
                        <span className="hover:text-[#0E63C6]">
                          ₹{Number(origRate).toLocaleString('en-IN')}
                        </span>
                      )}
                    </td>
                  );
                })}
              </tr>
            );
          })
        )}
    </>
  );
}
