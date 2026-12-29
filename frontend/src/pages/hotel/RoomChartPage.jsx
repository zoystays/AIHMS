import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Calendar as CalendarIcon,
  X,
  AlertCircle,
  Loader2,
  BedDouble,
} from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function addDaysIso(iso, delta) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + delta);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function formatDateHeader(iso) {
  const d = new Date(`${iso}T00:00:00`);
  return {
    weekday: d.toLocaleDateString('en-US', { weekday: 'short' }),
    day: d.toLocaleDateString('en-US', { day: '2-digit' }),
    month: d.toLocaleDateString('en-US', { month: 'short' }),
  };
}

const STATUS_LEGEND = [
  { key: 'check_in', label: 'Check-in', barClass: 'bg-purple-600 text-white', dotClass: 'bg-purple-600' },
  { key: 'check_out', label: 'Check-out', barClass: 'bg-rose-600 text-white', dotClass: 'bg-rose-600' },
  { key: 'in_house', label: 'In House', barClass: 'bg-emerald-600 text-white', dotClass: 'bg-emerald-600' },
  { key: 'checked_out', label: 'Checked Out', barClass: 'bg-slate-600 text-white', dotClass: 'bg-slate-600' },
  { key: 'booking', label: 'Booking', barClass: 'bg-blue-600 text-white', dotClass: 'bg-blue-600' },
  { key: 'hold_booking', label: 'Hold Booking', barClass: 'bg-amber-500 text-white', dotClass: 'bg-amber-500' },
  { key: 'blocked', label: 'Blocked', barClass: 'bg-red-700 text-white', dotClass: 'bg-red-700' },
];

const STATUS_STYLE_MAP = Object.fromEntries(STATUS_LEGEND.map((s) => [s.key, s]));

export default function RoomChartPage() {
  const [startDate, setStartDate] = useState(todayIso);
  const navigate = useNavigate();
  const [chartData, setChartData] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const latestRequestIdRef = useRef(0);
  const mutationVersionRef = useRef(0);
  const [cellAction, setCellAction] = useState(null);
  const [blockModal, setBlockModal] = useState(null);
  const [blockSaving, setBlockSaving] = useState(false);
  const [blockError, setBlockError] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedBooking, setSelectedBooking] = useState(null);

  const loadChart = useCallback(async (targetDate) => {
    const reqId = ++latestRequestIdRef.current;
    const mutVerAtStart = mutationVersionRef.current;
    setLoading(true);
    setError('');
    try {
      const res = await hotelOwnerApi.getRoomChart({ startDate: targetDate, days: 15 });
      if (reqId === latestRequestIdRef.current && mutVerAtStart === mutationVersionRef.current) {
        setChartData(res ? { ...res } : null);
        setRefreshTick((t) => t + 1);
      }
    } catch (err) {
      if (reqId === latestRequestIdRef.current) {
        setError(err?.message || 'Failed to load Room Chart.');
      }
    } finally {
      if (reqId === latestRequestIdRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadChart(startDate);
  }, [loadChart, startDate]);

  useEffect(() => {
    const onPropChange = () => loadChart(startDate);
    window.addEventListener('owner-property-changed', onPropChange);
    return () => window.removeEventListener('owner-property-changed', onPropChange);
  }, [loadChart, startDate]);

  const dates = useMemo(() => chartData?.dates || [], [chartData]);
  const roomTypes = useMemo(() => chartData?.room_types || [], [chartData]);
  const bookings = useMemo(() => chartData?.bookings || [], [chartData]);
  const blocks = useMemo(() => chartData?.blocks || [], [chartData]);
  const today = todayIso();

  const computeBarSpan = (checkin, checkout) => {
    if (!dates.length) return null;
    const first = dates[0];
    const last = dates[dates.length - 1];
    if (checkout <= first || checkin > last) return null;
    const startIdx = Math.max(0, dates.indexOf(checkin) !== -1 ? dates.indexOf(checkin) : 0);
    let endIdx = dates.length;
    const coIdx = dates.indexOf(checkout);
    if (coIdx !== -1) {
      endIdx = coIdx;
    }
    const span = Math.max(1, endIdx - startIdx);
    return { startIdx, span };
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Room Chart</h1>
          <p className="text-xs text-slate-500">
            {chartData?.property_name || 'Selected Property'} — Live room availability and reservations
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setStartDate((d) => addDaysIso(d, -1))}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Previous Date</span>
          </button>
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800">
            <CalendarIcon className="w-3.5 h-3.5 text-blue-600" />
            <span>{startDate}</span>
          </div>
          <button
            type="button"
            onClick={() => setStartDate((d) => addDaysIso(d, 1))}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <span>Next Date</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setStartDate(todayIso())}
            className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100 cursor-pointer"
          >
            Today
          </button>
          <button
            type="button"
            onClick={() => loadChart(startDate)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs">
        <span className="font-semibold text-slate-600">Status Legend:</span>
        {STATUS_LEGEND.map((item) => (
          <span key={item.key} className="inline-flex items-center gap-1.5 text-slate-700">
            <span className={`h-2.5 w-2.5 rounded-full ${item.dotClass}`} />
            <span>{item.label}</span>
          </span>
        ))}
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div key={refreshTick} className="rounded-xl border border-slate-300 bg-white shadow-xs overflow-hidden">
        {loading && !chartData ? (
          <div className="flex items-center justify-center py-16 text-sm text-slate-500 gap-2">
            <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
            <span>Loading Room Chart...</span>
          </div>
        ) : roomTypes.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-500">
            No room types found for this property.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <div className="min-w-[980px]">
              {/* Date Header */}
              <div className="grid border-b border-slate-300 bg-slate-50" style={{ gridTemplateColumns: `200px repeat(${dates.length}, minmax(64px, 1fr))` }}>
                <div className="px-3 py-2.5 text-xs font-semibold text-slate-700 border-r border-slate-300 flex items-center gap-1.5">
                  <BedDouble className="w-3.5 h-3.5 text-blue-600" />
                  <span>Room / Dates</span>
                </div>
                {dates.map((d) => {
                  const hdr = formatDateHeader(d);
                  const isToday = d === today;
                  return (
                    <div
                      key={d}
                      className={`px-1.5 py-2 text-center border-r border-slate-200 last:border-r-0 ${
                        isToday ? 'bg-blue-50 text-blue-700' : 'text-slate-700'
                      }`}
                    >
                      <div className="text-[10px] font-medium uppercase">{hdr.weekday}</div>
                      <div className="text-xs font-bold">{hdr.day}</div>
                      <div className="text-[10px] text-slate-500">{hdr.month}</div>
                    </div>
                  );
                })}
              </div>

              {/* Room Type Sections */}
              {roomTypes.map((rt) => {
                const rtBookings = bookings.filter(
                  (b) => b.room_type_id === rt.id || b.room_type_code === rt.code
                );
                const rtBlocks = blocks.filter((blk) => blk.room_type_id === rt.id);
                const hasPhysicalRooms = Array.isArray(rt.physical_rooms) && rt.physical_rooms.length > 0;

                return (
                  <div key={rt.id} className="border-b border-slate-300 last:border-b-0">
                    {/* Room Type Summary Row */}
                    <div
                      className="grid bg-slate-100/80 border-b border-slate-200"
                      style={{ gridTemplateColumns: `200px repeat(${dates.length}, minmax(64px, 1fr))` }}
                    >
                      <div className="px-3 py-2 text-xs font-semibold text-slate-900 border-r border-slate-300 flex items-center justify-between">
                        <span className="truncate">{rt.name}</span>
                        <span className="ml-1.5 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] text-slate-700">
                          {rt.total_rooms}
                        </span>
                      </div>
                      {dates.map((d) => {
                        const s = rt.daily_summary?.[d] || { available: rt.total_rooms, sold: 0, blocked: 0 };
                        const avail = s.available;
                        const badgeClass =
                          avail <= 0
                            ? 'bg-red-100 text-red-700'
                            : avail <= 2
                            ? 'bg-amber-100 text-amber-800'
                            : 'bg-emerald-100 text-emerald-700';
                        return (
                          <div
                            key={d}
                            title={`Avail: ${avail} | Sold: ${s.sold} | Blocked: ${s.blocked}`}
                            className="px-1 py-1.5 text-center border-r border-slate-200 last:border-r-0 flex items-center justify-center"
                          >
                            <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${badgeClass}`}>
                              {avail}
                            </span>
                            {s.blocked > 0 && (
                              <span className="ml-1 rounded px-1 py-0.5 text-[10px] font-semibold bg-amber-100 text-amber-800 border border-amber-300">
                                B:{s.blocked}
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    {/* Individual Physical Room Rows (if maintained) */}
                    {hasPhysicalRooms &&
                      rt.physical_rooms.map((pr) => {
                        const roomBookings = rtBookings.filter(
                          (b) => b.room_number && String(b.room_number) === String(pr.room_number)
                        );
                        const roomBlocks = rtBlocks.filter(
                          (blk) =>
                            (blk.physical_room_id && Number(blk.physical_room_id) === Number(pr.id)) ||
                            (blk.room_number && String(blk.room_number) === String(pr.room_number))
                        );
                        return (
                          <div
                            key={pr.id}
                            className="grid border-b border-slate-100 last:border-b-0 relative min-h-[34px]"
                            style={{ gridTemplateColumns: `200px repeat(${dates.length}, minmax(64px, 1fr))` }}
                          >
                            <div className="px-3 py-1.5 text-xs text-slate-700 border-r border-slate-300 flex items-center">
                              Room {pr.room_number}
                            </div>
                            <div
                              className="relative grid"
                              style={{
                                gridColumn: `2 / span ${dates.length}`,
                                gridTemplateColumns: `repeat(${dates.length}, minmax(64px, 1fr))`,
                              }}
                            >
                              {dates.map((d) => {
                                const blkForDate = (roomBlocks || []).find((blk) =>
                                  blk.start_date === blk.end_date
                                    ? d === blk.start_date
                                    : blk.start_date <= d && d < blk.end_date
                                );
                                return (
                                  <button
                                    key={d}
                                    type="button"
                                    onClick={() => {
                                      setBlockError('');
                                      setCellAction({ room: pr, roomType: rt, date: d, block: blkForDate || null });
                                    }}
                                    title={blkForDate ? `Blocked: ${blkForDate.reason || 'Blocked'}` : `Room ${pr.room_number} • ${d}`}
                                    className={`border-r border-slate-100 last:border-r-0 h-full w-full flex items-center justify-center cursor-pointer ${
                                      blkForDate
                                        ? 'bg-[#991B1B] text-white text-[10px] font-bold hover:bg-[#7F1D1D]'
                                        : 'hover:bg-blue-50/60'
                                    }`}
                                  >
                                    {blkForDate ? 'BLOCKED' : null}
                                  </button>
                                );
                              })}
                              {roomBookings.map((b) => {
                                const spanInfo = computeBarSpan(b.checkin_date, b.checkout_date);
                                if (!spanInfo) return null;
                                const style = STATUS_STYLE_MAP[b.chart_status] || STATUS_STYLE_MAP.booking;
                                return (
                                  <button
                                    key={b.id}
                                    type="button"
                                    onClick={() => setSelectedBooking({ ...b, room_type_name: rt.name })}
                                    style={{
                                      gridColumn: `${spanInfo.startIdx + 1} / span ${spanInfo.span}`,
                                      gridRow: 1,
                                    }}
                                    className={`m-1 px-2 py-0.5 rounded text-[11px] font-medium truncate text-left shadow-xs hover:opacity-90 cursor-pointer ${style.barClass}`}
                                    title={`${b.guest_name} (${b.checkin_date} → ${b.checkout_date})`}
                                  >
                                    {b.guest_name}
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        );
                      })}

                    {/* Unassigned / Room-Type-Level Reservations */}
                    {rtBookings
                      .filter((b) => !hasPhysicalRooms || !b.room_number)
                      .map((b) => {
                        const spanInfo = computeBarSpan(b.checkin_date, b.checkout_date);
                        if (!spanInfo) return null;
                        const style = STATUS_STYLE_MAP[b.chart_status] || STATUS_STYLE_MAP.booking;
                        return (
                          <div
                            key={`rt-b-${b.id}`}
                            className="grid border-b border-slate-100 last:border-b-0 min-h-[34px]"
                            style={{ gridTemplateColumns: `200px repeat(${dates.length}, minmax(64px, 1fr))` }}
                          >
                            <div className="px-3 py-1.5 text-[11px] text-slate-500 border-r border-slate-300 truncate">
                              {b.room_number ? `Room ${b.room_number}` : `${rt.name} (${b.num_rooms} rm)`}
                            </div>
                            <div
                              className="relative grid"
                              style={{
                                gridColumn: `2 / span ${dates.length}`,
                                gridTemplateColumns: `repeat(${dates.length}, minmax(64px, 1fr))`,
                              }}
                            >
                              {dates.map((d) => (
                                <div key={d} className="border-r border-slate-100 last:border-r-0 h-full" />
                              ))}
                              <button
                                type="button"
                                onClick={() => setSelectedBooking({ ...b, room_type_name: rt.name })}
                                style={{
                                  gridColumn: `${spanInfo.startIdx + 1} / span ${spanInfo.span}`,
                                  gridRow: 1,
                                }}
                                className={`m-1 px-2 py-0.5 rounded text-[11px] font-medium truncate text-left shadow-xs hover:opacity-90 cursor-pointer ${style.barClass}`}
                                title={`${b.guest_name} (${b.checkin_date} → ${b.checkout_date})`}
                              >
                                {b.guest_name}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Cell Action Popup (Create Reservation / Block Inventory / Unblock) */}
      {cellAction && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-xs w-full p-4 space-y-3 shadow-lg">
            <div className="text-xs font-bold text-slate-900">
              {cellAction.roomType?.name} — Room {cellAction.room?.room_number} ({cellAction.date})
            </div>
            {cellAction.block ? (
              <div className="space-y-2">
                <p className="text-xs text-slate-600">
                  Blocked: {cellAction.block.reason || 'Blocked'} ({cellAction.block.start_date} → {cellAction.block.end_date})
                </p>
                <button
                  type="button"
                  disabled={blockSaving}
                  onClick={async () => {
                    setBlockSaving(true);
                    try {
                      const targetBlock = cellAction.block;
                      const releasedId = targetBlock.id;
                      await hotelOwnerApi.deleteRoomBlock(releasedId);
                      mutationVersionRef.current += 1;
                      setCellAction(null);
                      setChartData((prev) => {
                        if (!prev) return prev;
                        const nextBlocks = (prev.blocks || []).filter((b) => Number(b.id) !== Number(releasedId));
                        const nextRoomTypes = (prev.room_types || []).map((rt) => {
                          if (Number(rt.id) !== Number(targetBlock.room_type_id)) return rt;
                          const nextSummary = { ...(rt.daily_summary || {}) };
                          Object.keys(nextSummary).forEach((d) => {
                            const inRange =
                              targetBlock.start_date === targetBlock.end_date
                                ? d === targetBlock.start_date
                                : targetBlock.start_date <= d && d < targetBlock.end_date;
                            if (inRange && nextSummary[d]) {
                              const curBlocked = Number(nextSummary[d].blocked || 0);
                              const curAvail = Number(nextSummary[d].available || 0);
                              nextSummary[d] = {
                                ...nextSummary[d],
                                blocked: Math.max(0, curBlocked - 1),
                                available: curAvail + 1,
                              };
                            }
                          });
                          return { ...rt, daily_summary: nextSummary };
                        });
                        return { ...prev, blocks: nextBlocks, room_types: nextRoomTypes };
                      });
                      setRefreshTick((t) => t + 1);
                    } catch (err) {
                      setBlockError(err?.message || 'Failed to unblock room.');
                    } finally {
                      setBlockSaving(false);
                    }
                  }}
                  className="w-full text-xs font-semibold bg-emerald-600 text-white py-2 rounded-lg hover:bg-emerald-700 disabled:opacity-50"
                >
                  {blockSaving ? 'Unblocking...' : 'Unblock Room'}
                </button>
              </div>
            ) : (
              <div className="space-y-2">
                <button
                  type="button"
                  onClick={() => {
                    setCellAction(null);
                    navigate(`/property/pms/make-reservation?checkin=${encodeURIComponent(cellAction.date)}`);
                  }}
                  className="w-full text-xs font-semibold bg-[#0E63C6] text-white py-2 rounded-lg hover:bg-[#0B52A5]"
                >
                  Create a Reservation
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const nextD = new Date(cellAction.date);
                    nextD.setDate(nextD.getDate() + 1);
                    setBlockModal({
                      room: cellAction.room,
                      roomType: cellAction.roomType,
                      startDate: cellAction.date,
                      endDate: nextD.toISOString().slice(0, 10),
                      reason: '',
                    });
                    setCellAction(null);
                  }}
                  className="w-full text-xs font-semibold bg-[#991B1B] text-white py-2 rounded-lg hover:bg-[#7F1D1D]"
                >
                  Block Inventory
                </button>
              </div>
            )}
            <button
              type="button"
              onClick={() => setCellAction(null)}
              className="w-full text-xs font-semibold text-slate-600 py-1.5 border border-slate-200 rounded-lg hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Block Inventory Confirmation Modal */}
      {blockModal && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 max-w-md w-full p-5 space-y-3 shadow-lg">
            <h3 className="text-sm font-bold text-slate-900">
              Block Room {blockModal.room?.room_number} ({blockModal.roomType?.name})
            </h3>
            {blockError && (
              <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">{blockError}</div>
            )}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Start Date</label>
                <input
                  type="date"
                  value={blockModal.startDate}
                  onChange={(e) => setBlockModal({ ...blockModal, startDate: e.target.value })}
                  className="w-full border border-slate-200 rounded px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">End Date</label>
                <input
                  type="date"
                  value={blockModal.endDate}
                  onChange={(e) => setBlockModal({ ...blockModal, endDate: e.target.value })}
                  className="w-full border border-slate-200 rounded px-2.5 py-1.5"
                />
              </div>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">Reason</label>
              <textarea
                rows={2}
                value={blockModal.reason}
                onChange={(e) => setBlockModal({ ...blockModal, reason: e.target.value })}
                placeholder="Enter block reason..."
                className="w-full text-xs border border-slate-200 rounded px-2.5 py-1.5"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setBlockModal(null)}
                className="text-xs font-semibold px-4 py-2 border border-slate-200 rounded-lg text-slate-700 hover:bg-slate-50"
              >
                NO
              </button>
              <button
                type="button"
                disabled={blockSaving}
                onClick={async () => {
                  setBlockSaving(true);
                  setBlockError('');
                  try {
                    const created = await hotelOwnerApi.createRoomBlock({
                      room_type_id: String(
                        blockModal.roomType?.code || blockModal.roomType?.room_type_code || blockModal.roomType?.id || ''
                      ),
                      quantity: 1,
                      physical_room_id: Number(blockModal.room.id),
                      start_date: blockModal.startDate,
                      end_date: blockModal.endDate,
                      reason: blockModal.reason.trim() || 'Maintenance',
                    });
                    mutationVersionRef.current += 1;
                    const rtId = blockModal.roomType?.id;
                    const bStart = created?.start_date || blockModal.startDate;
                    const bEnd = created?.end_date || blockModal.endDate;
                    const bRoomId = Number(blockModal.room.id);
                    const bRoomNum = blockModal.room.room_number;
                    setBlockModal(null);
                    if (created?.id) {
                      setChartData((prev) => {
                        if (!prev) return prev;
                        const nextBlocks = [
                          ...(prev.blocks || []),
                          {
                            id: created.id,
                            room_type_id: rtId,
                            physical_room_id: bRoomId,
                            room_number: bRoomNum,
                            start_date: bStart,
                            end_date: bEnd,
                            blocked_rooms: created.quantity || 1,
                            reason: created.reason || 'Maintenance',
                          },
                        ];
                        const nextRoomTypes = (prev.room_types || []).map((rt) => {
                          if (Number(rt.id) !== Number(rtId)) return rt;
                          const nextSummary = { ...(rt.daily_summary || {}) };
                          Object.keys(nextSummary).forEach((d) => {
                            const inRange = bStart === bEnd ? d === bStart : bStart <= d && d < bEnd;
                            if (inRange && nextSummary[d]) {
                              const curBlocked = Number(nextSummary[d].blocked || 0);
                              const curAvail = Number(nextSummary[d].available || 0);
                              nextSummary[d] = {
                                ...nextSummary[d],
                                blocked: curBlocked + 1,
                                available: Math.max(0, curAvail - 1),
                              };
                            }
                          });
                          return { ...rt, daily_summary: nextSummary };
                        });
                        return { ...prev, blocks: nextBlocks, room_types: nextRoomTypes };
                      });
                      setRefreshTick((t) => t + 1);
                    }
                  } catch (err) {
                    setBlockError(err?.message || 'Failed to block room.');
                  } finally {
                    setBlockSaving(false);
                  }
                }}
                className="text-xs font-semibold px-4 py-2 bg-[#991B1B] text-white rounded-lg hover:bg-[#7F1D1D] disabled:opacity-50"
              >
                {blockSaving ? 'BLOCKING...' : 'YES BLOCK'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Booking Details Modal */}
      {selectedBooking && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white shadow-xl overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-slate-900">Booking Details</h2>
              <button
                type="button"
                onClick={() => setSelectedBooking(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-2.5 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-500">Booking ID</span>
                <span className="font-semibold text-slate-900">
                  {selectedBooking.booking_reference || selectedBooking.id}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Booking Source</span>
                <span className="font-medium text-slate-900">{selectedBooking.source}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Guest Name</span>
                <span className="font-medium text-slate-900">{selectedBooking.guest_name}</span>
              </div>
              {selectedBooking.guest_phone && (
                <div className="flex justify-between">
                  <span className="text-slate-500">Contact Number</span>
                  <span className="font-medium text-slate-900">{selectedBooking.guest_phone}</span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-500">Check-in</span>
                <span className="font-medium text-slate-900">{selectedBooking.checkin_date}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Check-out</span>
                <span className="font-medium text-slate-900">{selectedBooking.checkout_date}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Room Type</span>
                <span className="font-medium text-slate-900">{selectedBooking.room_type_name}</span>
              </div>
              {selectedBooking.room_number && (
                <div className="flex justify-between">
                  <span className="text-slate-500">Room Number</span>
                  <span className="font-medium text-slate-900">{selectedBooking.room_number}</span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-500">Status</span>
                <span className="font-medium capitalize text-slate-900">
                  {selectedBooking.status?.replace('_', ' ')}
                </span>
              </div>
              {selectedBooking.total_amount !== null && selectedBooking.total_amount !== undefined && (
                <div className="flex justify-between border-t border-slate-200 pt-2">
                  <span className="text-slate-600 font-medium">Booking Amount</span>
                  <span className="font-semibold text-slate-900">
                    ₹{Number(selectedBooking.total_amount).toFixed(2)}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
