import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BedDouble, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, Lock, RotateCcw, Save, X } from 'lucide-react';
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
  const [expandedInventory, setExpandedInventory] = useState({});
  const [bookingModal, setBookingModal] = useState(null);
  const [inventoryModal, setInventoryModal] = useState(null);
  const [modalUnblockQty, setModalUnblockQty] = useState('1');
  const [modalBlockQty, setModalBlockQty] = useState('1');
  const [modalBlockReason, setModalBlockReason] = useState('Maintenance');
  const [modalSubmitting, setModalSubmitting] = useState(false);
  const [modalError, setModalError] = useState('');
  const requestSeqRef = useRef(0);

  const loadGrid = useCallback(async (dateStr) => {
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

  const dirtyCount = Object.keys(rateEdits).length + Object.keys(invEdits).length;

  useEffect(() => {
    const handleRefreshIfClean = () => {
      if (document.visibilityState === 'visible' && !saving && dirtyCount === 0) {
        loadGrid(startDate);
      }
    };
    window.addEventListener('focus', handleRefreshIfClean);
    document.addEventListener('visibilitychange', handleRefreshIfClean);
    return () => {
      window.removeEventListener('focus', handleRefreshIfClean);
      document.removeEventListener('visibilitychange', handleRefreshIfClean);
    };
  }, [startDate, saving, dirtyCount, loadGrid]);

  const toggleRoom = (roomCode) => {
    setCollapsedRooms((prev) => ({ ...prev, [roomCode]: !prev[roomCode] }));
  };

  const toggleInventory = (roomCode) => {
    setExpandedInventory((prev) => ({ ...prev, [roomCode]: !prev[roomCode] }));
  };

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

  const dates = (grid?.dates || []).slice(0, 7);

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

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setSaveMessage('');
              setStartDate((prev) => shiftIsoDate(prev, -7));
            }}
            aria-label="Previous Week"
            title="Previous Week"
            className="p-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>

          <BookingCalendarPicker
            value={startDate}
            onChange={(nextDate) => {
              if (nextDate) {
                setSaveMessage('');
                setStartDate(nextDate);
              }
            }}
            ariaLabel="Start date"
          />

          <button
            type="button"
            onClick={() => {
              setSaveMessage('');
              setStartDate((prev) => shiftIsoDate(prev, 7));
            }}
            aria-label="Next Week"
            title="Next Week"
            className="p-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 cursor-pointer"
          >
            <ChevronRight className="w-4 h-4" />
          </button>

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
                  ? `Save (${dirtyCount})`
                  : 'Save'}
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
                <th className="sticky left-0 z-20 bg-[#F4F6F9] py-3 px-2.5 w-[140px] min-w-[140px] border-r border-slate-200">
                  Room Category
                </th>
                <th className="sticky left-[140px] z-20 bg-[#F4F6F9] py-3 px-2 w-[85px] min-w-[85px] border-r border-slate-200">
                  Meal Plan
                </th>
                <th className="sticky left-[225px] z-20 bg-[#F4F6F9] py-3 px-2.5 w-[125px] min-w-[125px] border-r border-slate-300">
                  Occupancy / Base
                </th>
                {dates.map((d) => {
                  const hdr = formatDateHeader(d);
                  return (
                    <th
                      key={d}
                      className="py-2 px-1.5 text-center min-w-[68px] border-r border-slate-200 last:border-r-0"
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
                  const isInvExpanded = Boolean(expandedInventory[rt.id]);
                  const invSubRows = isInvExpanded ? 3 : 0;
                  const rateRowsCount = isCollapsed ? 0 : rt.totalRateRows;
                  const roomSpan = 1 + invSubRows + rateRowsCount;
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
                      isInvExpanded={isInvExpanded}
                      roomSpan={roomSpan}
                      topBorderCls={topBorderCls}
                      onToggle={() => toggleRoom(rt.id)}
                      onToggleInventory={() => toggleInventory(rt.id)}
                      onOpenBookingModal={(dateIso, bookings) =>
                        setBookingModal({ roomName: rt.name, dateIso, bookings })
                      }
                      onOpenInventoryModal={(dateIso, dayInfo) => {
                        const total = Number(rt.total_rooms || 0);
                        const sold = Number(dayInfo?.sold_rooms ?? 0);
                        const blocked = Number(dayInfo?.blocked_rooms ?? 0);
                        const available = Math.max(0, Number(dayInfo?.available_rooms ?? total - sold - blocked));
                        setModalError('');
                        setModalUnblockQty(blocked > 0 ? '1' : '0');
                        setModalBlockQty(available > 0 ? '1' : '0');
                        setModalBlockReason('Maintenance');
                        setInventoryModal({
                          roomTypeId: rt.id,
                          roomName: rt.name,
                          dateIso,
                          total,
                          sold,
                          blocked,
                          available,
                          bookings: dayInfo?.bookings || [],
                        });
                      }}
                    />
                  );
                })
              )}

              {!loading && groupedRoomCategories.length > 0 && (
                <>
                  <tr className="bg-slate-50/90 border-t-2 border-slate-300">
                    <td
                      colSpan={3}
                      className="sticky left-0 z-10 bg-slate-50 py-2.5 px-3 font-semibold text-slate-800 border-r border-slate-300"
                    >
                      Available Rooms
                    </td>
                    {dates.map((d) => {
                      const availableSum = groupedRoomCategories.reduce((sum, rt) => {
                        const dayInfo = rt.availByDate[d];
                        const total = Number(rt.total_rooms || 0);
                        if (!dayInfo) return sum + total;
                        if (dayInfo.available_rooms !== undefined && dayInfo.available_rooms !== null) {
                          return sum + Number(dayInfo.available_rooms);
                        }
                        const sold = Number(dayInfo.sold_rooms ?? 0);
                        const blocked = Number(dayInfo.blocked_rooms ?? 0);
                        return sum + Math.max(0, total - sold - blocked);
                      }, 0);
                      return (
                        <td
                          key={`summary-avail-${d}`}
                          className="py-2.5 px-1.5 text-center border-r border-slate-200 last:border-r-0 font-bold text-slate-900"
                        >
                          {availableSum}
                        </td>
                      );
                    })}
                  </tr>

                  <tr className="bg-[#F8FAFC] border-t border-slate-200">
                    <td
                      colSpan={3}
                      className="sticky left-0 z-10 bg-[#F8FAFC] py-2.5 px-3 font-semibold text-slate-700 border-r border-slate-300"
                    >
                      Occupancy Percentage
                    </td>
                    {dates.map((d) => {
                      const totalRooms = groupedRoomCategories.reduce(
                        (sum, rt) => sum + Number(rt.total_rooms || 0),
                        0
                      );
                      const soldRooms = groupedRoomCategories.reduce(
                        (sum, rt) => sum + Number(rt.availByDate[d]?.sold_rooms ?? 0),
                        0
                      );
                      const blockedRooms = groupedRoomCategories.reduce(
                        (sum, rt) => sum + Number(rt.availByDate[d]?.blocked_rooms ?? 0),
                        0
                      );
                      const occPct =
                        totalRooms > 0
                          ? Math.min(
                              100,
                              Math.max(0, Math.round(((soldRooms + blockedRooms) / totalRooms) * 100))
                            )
                          : 0;
                      return (
                        <td
                          key={`summary-occ-${d}`}
                          className="py-2.5 px-1.5 text-center border-r border-slate-200 last:border-r-0 font-bold text-[#0E63C6]"
                        >
                          {occPct}%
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

      {inventoryModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-lg p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">
                Inventory Details — {inventoryModal.roomName} ({inventoryModal.dateIso})
              </h3>
              <button
                type="button"
                disabled={modalSubmitting}
                onClick={() => {
                  setInventoryModal(null);
                  setModalError('');
                }}
                className="p-1 rounded text-slate-400 hover:text-slate-700 cursor-pointer disabled:opacity-50"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-4 gap-2 text-center text-xs">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <div className="text-slate-500 font-medium">Total</div>
                <div className="text-base font-bold text-slate-900 mt-0.5">{inventoryModal.total}</div>
              </div>
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-2.5">
                <div className="text-emerald-700 font-medium">Sold</div>
                <div className="text-base font-bold text-emerald-800 mt-0.5">{inventoryModal.sold}</div>
              </div>
              <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5">
                <div className="text-amber-700 font-medium">Blocked</div>
                <div className="text-base font-bold text-amber-800 mt-0.5">{inventoryModal.blocked}</div>
              </div>
              <div className="rounded-lg bg-blue-50 border border-blue-200 p-2.5">
                <div className="text-[#0E63C6] font-medium">Available</div>
                <div className="text-base font-bold text-[#0E63C6] mt-0.5">{inventoryModal.available}</div>
              </div>
            </div>

            {modalError && (
              <div className="px-3 py-2 rounded-lg bg-red-50 border border-red-200 text-xs font-medium text-red-700">
                {modalError}
              </div>
            )}

            {inventoryModal.blocked > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/40 p-3.5 space-y-2.5">
                <div className="text-xs font-bold text-amber-900">Unblock Rooms</div>
                <div className="flex items-center gap-3">
                  <label className="text-xs text-slate-700 font-medium shrink-0">
                    Quantity to unblock:
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={inventoryModal.blocked}
                    step={1}
                    value={modalUnblockQty}
                    onChange={(e) => {
                      setModalError('');
                      setModalUnblockQty(e.target.value);
                    }}
                    className="w-20 px-2 py-1 text-center rounded-md border border-slate-300 bg-white text-xs font-bold text-slate-900 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
                  />
                  <span className="text-[11px] text-slate-500">
                    (max {inventoryModal.blocked})
                  </span>
                </div>
                {(() => {
                  const qtyNum = Number(modalUnblockQty);
                  const valid = Number.isInteger(qtyNum) && qtyNum >= 1 && qtyNum <= inventoryModal.blocked;
                  return valid ? (
                    <div className="text-[11px] text-slate-600">
                      After Unblock: <strong className="text-amber-800">Blocked = {inventoryModal.blocked - qtyNum}</strong>
                      {' · '}
                      <strong className="text-[#0E63C6]">Available = {inventoryModal.available + qtyNum}</strong>
                    </div>
                  ) : null;
                })()}
                <button
                  type="button"
                  disabled={modalSubmitting}
                  onClick={async () => {
                    const qtyNum = Number(modalUnblockQty);
                    if (!Number.isInteger(qtyNum) || qtyNum < 1 || qtyNum > inventoryModal.blocked) {
                      setModalError(`Enter a valid quantity between 1 and ${inventoryModal.blocked}.`);
                      return;
                    }
                    setModalSubmitting(true);
                    setModalError('');
                    try {
                      const res = await adminApi.unblockRooms({
                        roomTypeId: inventoryModal.roomTypeId,
                        quantity: qtyNum,
                        startDate: inventoryModal.dateIso,
                        endDate: inventoryModal.dateIso,
                      });
                      setSaveMessage(res?.message || `Unblocked ${qtyNum} room(s) successfully.`);
                      setInventoryModal(null);
                      await loadGrid(startDate);
                    } catch (err) {
                      setModalError(err?.message || 'Failed to unblock rooms.');
                    } finally {
                      setModalSubmitting(false);
                    }
                  }}
                  className="px-3.5 py-1.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B4FA0] text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  {modalSubmitting ? 'Unblocking...' : 'Confirm Unblock'}
                </button>
              </div>
            )}

            {inventoryModal.available > 0 && (
              <div className="rounded-lg border border-slate-200 bg-slate-50/60 p-3.5 space-y-2.5">
                <div className="text-xs font-bold text-slate-800">Block Rooms</div>
                <div className="flex flex-wrap items-center gap-3">
                  <label className="text-xs text-slate-700 font-medium">Qty:</label>
                  <input
                    type="number"
                    min={1}
                    max={inventoryModal.available}
                    step={1}
                    value={modalBlockQty}
                    onChange={(e) => {
                      setModalError('');
                      setModalBlockQty(e.target.value);
                    }}
                    className="w-20 px-2 py-1 text-center rounded-md border border-slate-300 bg-white text-xs font-bold text-slate-900 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
                  />
                  <select
                    value={modalBlockReason}
                    onChange={(e) => setModalBlockReason(e.target.value)}
                    className="px-2 py-1 rounded-md border border-slate-300 bg-white text-xs text-slate-800"
                  >
                    <option value="Maintenance">Maintenance</option>
                    <option value="Renovation">Renovation</option>
                    <option value="Owner Use">Owner Use</option>
                    <option value="Temporary Closure">Temporary Closure</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
                <button
                  type="button"
                  disabled={modalSubmitting}
                  onClick={async () => {
                    const qtyNum = Number(modalBlockQty);
                    if (!Number.isInteger(qtyNum) || qtyNum < 1 || qtyNum > inventoryModal.available) {
                      setModalError(`Enter a valid quantity between 1 and ${inventoryModal.available}.`);
                      return;
                    }
                    setModalSubmitting(true);
                    setModalError('');
                    try {
                      await adminApi.createRoomBlock({
                        roomTypeId: inventoryModal.roomTypeId,
                        quantity: qtyNum,
                        startDate: inventoryModal.dateIso,
                        endDate: inventoryModal.dateIso,
                        reason: modalBlockReason,
                      });
                      setSaveMessage(`Blocked ${qtyNum} room(s) for ${inventoryModal.roomName} on ${inventoryModal.dateIso}.`);
                      setInventoryModal(null);
                      await loadGrid(startDate);
                    } catch (err) {
                      setModalError(err?.message || 'Failed to block rooms.');
                    } finally {
                      setModalSubmitting(false);
                    }
                  }}
                  className="px-3.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-800 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  {modalSubmitting ? 'Blocking...' : 'Confirm Block'}
                </button>
              </div>
            )}

            {inventoryModal.bookings.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-bold text-slate-700">Booking Engine Reservations</div>
                <div className="divide-y divide-slate-100 max-h-40 overflow-y-auto text-xs border border-slate-100 rounded-lg px-3">
                  {inventoryModal.bookings.map((b) => (
                    <div key={b.booking_id} className="py-1.5 flex items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-slate-900">{b.booking_id}</span>
                        <span className="text-slate-500"> · {b.customer_name} ({b.num_rooms} room)</span>
                      </div>
                      <span className="px-1.5 py-0.5 rounded bg-blue-50 text-[#0E63C6] font-semibold capitalize">
                        {b.state}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {bookingModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-lg p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">
                Booking Engine Reservations — {bookingModal.roomName} ({bookingModal.dateIso})
              </h3>
              <button
                type="button"
                onClick={() => setBookingModal(null)}
                className="p-1 rounded text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto text-xs">
              {bookingModal.bookings.map((b) => (
                <div key={b.booking_id} className="py-2 flex items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">
                      {b.booking_id} · {b.customer_name}
                    </div>
                    <div className="text-slate-500">
                      {b.checkin_date} → {b.checkout_date} · {b.num_rooms} room(s)
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-blue-50 text-[#0E63C6] font-semibold capitalize">
                    {b.state}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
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
  isInvExpanded,
  roomSpan,
  topBorderCls,
  onToggle,
  onToggleInventory,
  onOpenBookingModal,
  onOpenInventoryModal,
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
          className={`sticky left-[140px] z-10 bg-[#F8FAFC] py-2.5 px-2.5 border-r border-slate-300 ${topBorderCls}`}
        >
          <button
            type="button"
            onClick={onToggleInventory}
            aria-expanded={isInvExpanded}
            className="w-full flex items-center justify-between gap-2 text-left cursor-pointer group"
          >
            <div>
              <div className="font-semibold text-slate-800 group-hover:text-[#0E63C6] transition-colors">
                Inventory
              </div>
              <div className="text-[11px] text-slate-500">Available / Breakdown</div>
            </div>
            <span className="p-0.5 rounded hover:bg-slate-200/60 text-slate-500">
              {isInvExpanded ? (
                <ChevronDown className="w-4 h-4" />
              ) : (
                <ChevronRight className="w-4 h-4" />
              )}
            </span>
          </button>
        </td>

        {dates.map((d) => {
          const dayInfo = rt.availByDate[d];
          const total = Number(rt.total_rooms || 0);
          const origAvail = dayInfo ? Number(dayInfo.available_rooms) : total;
          const sold = dayInfo ? Number(dayInfo.sold_rooms ?? 0) : Math.max(0, total - origAvail);
          const maxEditable = Math.max(0, total - sold);
          const editKey = `${rt.id}|${d}`;
          const isDirty = editKey in invEdits;
          const cellKey = `inv|${editKey}`;
          const isEditing = editingCell === cellKey;
          const currentVal = isDirty ? invEdits[editKey] : origAvail;
          const numericAvail = Number.isFinite(Number(currentVal)) && currentVal !== '' ? Number(currentVal) : 0;
          const isLocked = numericAvail <= 0 && total > 0;

          let availCellCls = '';
          let availStatus = 'Sold Out';
          if (numericAvail <= 0) {
            availCellCls = 'bg-red-50/80 text-red-700 font-semibold';
            availStatus = 'Sold Out';
          } else if (total > 0 && numericAvail < total) {
            availCellCls = 'bg-amber-50/80 text-amber-800 font-semibold';
            availStatus = 'Medium';
          } else if (total > 0 && numericAvail >= total) {
            availCellCls = 'bg-emerald-50/80 text-emerald-700 font-semibold';
            availStatus = 'Full';
          }

          let soldColorCls = 'text-slate-400';
          if (isLocked) {
            soldColorCls = 'text-red-600 font-semibold';
          } else if (sold > 0) {
            soldColorCls = 'text-emerald-700 font-semibold';
          }

          return (
            <td
              key={`${rt.id}-inv-${d}`}
              onClick={() => setEditingCell(cellKey)}
              title={`Available: ${numericAvail} / ${total} (${availStatus})`}
              className={`py-2 px-2 text-center border-r border-slate-200 last:border-r-0 cursor-pointer ${
                isDirty ? 'bg-blue-50/70' : availCellCls
              } ${topBorderCls}`}
            >
              {isEditing || isDirty ? (
                <input
                  type="number"
                  min={0}
                  max={maxEditable}
                  step={1}
                  autoFocus={isEditing}
                  value={currentVal}
                  onChange={(e) => onInvChange(rt.id, d, maxEditable, origAvail, e.target.value)}
                  onBlur={() => setEditingCell(null)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') {
                      onInvChange(rt.id, d, maxEditable, origAvail, String(origAvail));
                      setEditingCell(null);
                    } else if (e.key === 'Enter') {
                      setEditingCell(null);
                    }
                  }}
                  aria-label={`${rt.name} available rooms on ${d}`}
                  className="w-14 px-1 py-1 text-center rounded-md border border-[#0E63C6] bg-white text-xs font-bold text-[#0E63C6] focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
                />
              ) : (
                <div className="font-bold text-slate-900 flex items-center justify-center gap-1 hover:text-[#0E63C6]">
                  {isLocked && <Lock className="w-3 h-3 text-red-600 shrink-0" />}
                  <span>{numericAvail}</span>
                </div>
              )}
              <div className={`text-[10.5px] mt-0.5 ${soldColorCls}`}>{sold} Sold</div>
            </td>
          );
        })}
      </tr>

      {/* Independent Inventory Dropdown Sub-Rows: Sold (Green), Booking (Blue), Blocked (Amber) */}
      {isInvExpanded && (
        <>
          <tr className="bg-emerald-50/40">
            <td
              colSpan={2}
              className="sticky left-[140px] z-10 bg-emerald-50/95 py-2 px-2.5 border-r border-slate-300"
            >
              <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-100 text-emerald-800">
                Sold
              </span>
            </td>
            {dates.map((d) => {
              const sold = Number(rt.availByDate[d]?.sold_rooms ?? 0);
              return (
                <td
                  key={`${rt.id}-sold-${d}`}
                  className="py-2 px-2 text-center border-r border-slate-200 last:border-r-0 font-bold text-emerald-700"
                >
                  {sold}
                </td>
              );
            })}
          </tr>

          <tr className="bg-blue-50/40">
            <td
              colSpan={2}
              className="sticky left-[140px] z-10 bg-blue-50/95 py-2 px-2.5 border-r border-slate-300"
            >
              <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold bg-blue-100 text-[#0E63C6]">
                Booking
              </span>
            </td>
            {dates.map((d) => {
              const dayInfo = rt.availByDate[d];
              const bookingRooms = Number(dayInfo?.booking_rooms ?? 0);
              const details = dayInfo?.bookings || [];
              return (
                <td
                  key={`${rt.id}-booking-${d}`}
                  className="py-2 px-2 text-center border-r border-slate-200 last:border-r-0 font-bold text-[#0E63C6]"
                >
                  {bookingRooms > 0 && details.length > 0 ? (
                    <button
                      type="button"
                      onClick={() => onOpenBookingModal(d, details)}
                      className="px-2 py-0.5 rounded hover:bg-blue-100 underline decoration-dotted cursor-pointer"
                    >
                      {bookingRooms}
                    </button>
                  ) : (
                    <span>{bookingRooms}</span>
                  )}
                </td>
              );
            })}
          </tr>

          <tr className="bg-amber-50/40">
            <td
              colSpan={2}
              className="sticky left-[140px] z-10 bg-amber-50/95 py-2 px-2.5 border-r border-slate-300"
            >
              <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold bg-amber-100 text-amber-800">
                Blocked
              </span>
            </td>
            {dates.map((d) => {
              const dayInfo = rt.availByDate[d];
              const blocked = Number(dayInfo?.blocked_rooms ?? 0);
              return (
                <td
                  key={`${rt.id}-blocked-${d}`}
                  className="py-2 px-2 text-center border-r border-slate-200 last:border-r-0 font-bold text-amber-700"
                >
                  <button
                    type="button"
                    onClick={() => onOpenInventoryModal(d, dayInfo)}
                    title="Manage blocked / unblocked rooms"
                    className="px-2 py-0.5 rounded hover:bg-amber-100 underline decoration-dotted cursor-pointer"
                  >
                    {blocked}
                  </button>
                </td>
              );
            })}
          </tr>
        </>
      )}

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
                    className={`sticky left-[140px] z-10 bg-slate-50/90 align-middle py-2 px-2.5 border-r border-slate-200 ${mealBorderCls}`}
                  >
                    <div className="font-bold text-slate-900">{mealGroup.mealPlan}</div>
                  </td>
                )}

                <td
                  className={`sticky left-[225px] z-10 bg-white py-2 px-2.5 border-r border-slate-300 ${mealBorderCls}`}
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

                  return (
                    <td
                      key={`${rt.id}-${rp.id}-${d}`}
                      onClick={() => setEditingCell(cellKey)}
                      className={`py-2 px-2 text-center border-r border-slate-200 last:border-r-0 font-medium cursor-pointer ${
                        isDirty ? 'bg-blue-50/70 text-[#0E63C6]' : 'text-slate-800'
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
                          className="w-16 px-1 py-1 text-center rounded-md border border-[#0E63C6] bg-white text-xs font-bold text-[#0E63C6] focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20"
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
