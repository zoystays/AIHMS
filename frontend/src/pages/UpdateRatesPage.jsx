import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useOutletContext, useSearchParams } from 'react-router-dom';
import { IndianRupee, Building2, Calendar, CheckCircle2, AlertTriangle, Save } from 'lucide-react';
import { adminApi } from '../services/api';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export default function UpdateRatesPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const [searchParams, setSearchParams] = useSearchParams();
  const urlPropId = searchParams.get('property_id') || '';
  const [hotels, setHotels] = useState([]);
  const [propertyId, setPropertyId] = useState(urlPropId);
  const [startDate, setStartDate] = useState(todayIso);
  const [grid, setGrid] = useState(null);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(true);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState('');
  const [publishResult, setPublishResult] = useState(null);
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

  const loadRates = useCallback(async (propId, dateStr) => {
    if (!propId) return;
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.getRatesGrid({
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
      setError(err?.message || 'Failed to load room rates.');
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (propertyId) {
      loadRates(propertyId, startDate);
    }
  }, [propertyId, startDate, loadRates]);

  const flatPlans = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const rows = [];
    for (const rt of grid?.room_types || []) {
      for (const rp of rt.rates || []) {
        if (
          !q ||
          rt.name.toLowerCase().includes(q) ||
          rt.id.toLowerCase().includes(q) ||
          rp.label.toLowerCase().includes(q) ||
          rp.id.toLowerCase().includes(q)
        ) {
          rows.push({
            roomCode: rt.id,
            roomName: rt.name,
            planCode: rp.id,
            planLabel: rp.label,
            baseRate: rp.base,
          });
        }
      }
    }
    return rows;
  }, [grid, searchQuery]);

  const dirtyCount = Object.keys(edits).length;

  const handleCellChange = (roomCode, planCode, dateIso, baseRate, rawVal) => {
    setPublishResult(null);
    setError('');
    const editKey = `${roomCode}|${planCode}|${dateIso}`;
    if (rawVal === '') {
      setEdits((prev) => ({ ...prev, [editKey]: '' }));
      return;
    }
    const num = Number(rawVal);
    if (!Number.isInteger(num) || num < 0 || num > 10000000) {
      setError(`Rate for ${planCode} on ${dateIso} must be an integer between 0 and 10,000,000.`);
      return;
    }
    const orig = grid?.rates?.[`${planCode}|${dateIso}`] ?? baseRate;
    setEdits((prev) => {
      const next = { ...prev };
      if (num === orig) {
        delete next[editKey];
      } else {
        next[editKey] = num;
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
      const res = await adminApi.publishRates({
        propertyId,
        updates,
      });
      setPublishResult({
        message: res?.message || 'Rates published.',
        aiosell: res?.aiosell_sync || null,
      });
      await loadRates(propertyId, startDate);
    } catch (err) {
      setError(err?.message || 'Failed to publish rates.');
    } finally {
      setPublishing(false);
    }
  };

  const dates = grid?.dates || [];
  const syncWarning =
    publishResult?.aiosell &&
    ((!publishResult.aiosell.pushed && !publishResult.aiosell.skipped) ||
      (Array.isArray(publishResult.aiosell.warnings) && publishResult.aiosell.warnings.length > 0));

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Update Rates</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Daily rate management and Aiosell channel publishing across registered properties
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
                  setPublishResult(null);
                  setPropertyId(nextId);
                  setSearchParams({ property_id: nextId }, { replace: true });
                }}
                aria-label="Select property for rates"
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
                  setPublishResult(null);
                  setStartDate(e.target.value);
                }
              }}
              aria-label="Rate window start date"
              className="pl-8 pr-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#0E63C6]"
            />
          </div>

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
          <span>{publishResult.message}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[820px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Room &amp; Rate Plan</th>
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
                  <td colSpan={2 + Math.max(dates.length, 1)} className="py-10 text-center text-sm text-slate-500">
                    Loading daily rates...
                  </td>
                </tr>
              ) : flatPlans.length === 0 ? (
                <tr>
                  <td colSpan={2 + Math.max(dates.length, 1)} className="py-10 text-center text-sm text-slate-500">
                    <IndianRupee className="w-6 h-6 mx-auto text-slate-300 mb-2" />
                    No rate plans found for this property.
                  </td>
                </tr>
              ) : (
                flatPlans.map((rp) => (
                  <tr
                    key={`${rp.roomCode}-${rp.planCode}`}
                    className="hover:bg-slate-50/70 transition-colors"
                  >
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900">{rp.planLabel}</div>
                      <div className="text-[11px] text-slate-500">
                        {rp.roomName}{' '}
                        <span className="font-mono text-slate-400">({rp.planCode})</span>
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-right font-semibold text-slate-700">
                      ₹{Number(rp.baseRate || 0).toLocaleString('en-IN')}
                    </td>
                    {dates.map((d) => {
                      const editKey = `${rp.roomCode}|${rp.planCode}|${d}`;
                      const gridKey = `${rp.planCode}|${d}`;
                      const currentVal =
                        editKey in edits ? edits[editKey] : (grid?.rates?.[gridKey] ?? rp.baseRate);
                      const isDirty = editKey in edits;
                      return (
                        <td key={editKey} className="py-2.5 px-2 text-center">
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
