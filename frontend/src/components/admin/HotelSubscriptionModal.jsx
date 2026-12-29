import React, { useEffect, useState } from 'react';
import { Calendar, CheckCircle2, Clock, History, Loader2, X } from 'lucide-react';
import { adminApi } from '../../services/api';

export default function HotelSubscriptionModal({ hotel, canManage, onClose }) {
  const [sub, setSub] = useState(null);
  const [audits, setAudits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [months, setMonths] = useState(1);
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [subRes, auditRes] = await Promise.all([
        adminApi.getHotelSubscription(hotel.id),
        adminApi.getHotelSubscriptionAudit(hotel.id),
      ]);
      setSub(subRes);
      setAudits(Array.isArray(auditRes) ? auditRes : []);
    } catch (err) {
      setError(err?.message || 'Failed to load subscription details.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [hotel.id]);

  const handleAction = async (mode) => {
    setSaving(true);
    setError('');
    try {
      const payload = { months: Number(months) || 1, reason: reason.trim() };
      if (mode === 'activate') {
        await adminApi.activateHotelSubscription(hotel.id, payload);
      } else {
        await adminApi.extendHotelSubscription(hotel.id, payload);
      }
      setReason('');
      await loadData();
    } catch (err) {
      setError(err?.message || `Failed to ${mode} subscription.`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-lg rounded-2xl bg-white shadow-xl border border-slate-200 overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Hotel Subscription</h3>
            <p className="text-xs text-slate-500">{hotel.name} (ID #{hotel.id})</p>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
          {error && <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">{error}</div>}

          {loading ? (
            <div className="flex items-center justify-center py-8 text-xs text-slate-500 gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
              <span>Loading subscription...</span>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
                <div>
                  <span className="text-slate-500 block">Status</span>
                  <span className={`inline-flex items-center gap-1 font-bold uppercase mt-0.5 ${sub?.is_active ? 'text-emerald-700' : 'text-red-700'}`}>
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {sub?.status || 'inactive'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Remaining Validity</span>
                  <span className="font-semibold text-slate-800 mt-0.5 inline-flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5 text-slate-400" />
                    {sub?.days_remaining ?? 0} days
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Start Date</span>
                  <span className="font-semibold text-slate-800 mt-0.5 inline-flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-slate-400" />
                    {sub?.start_date || '—'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Expiry Date</span>
                  <span className="font-semibold text-slate-800 mt-0.5 inline-flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-slate-400" />
                    {sub?.expiry_date || '—'}
                  </span>
                </div>
              </div>

              {canManage && (
                <div className="rounded-xl border border-slate-200 p-3.5 space-y-3">
                  <div className="text-xs font-semibold text-slate-800">Activate / Extend Subscription</div>
                  <div className="grid grid-cols-3 gap-2">
                    <select
                      value={months}
                      onChange={(e) => setMonths(Number(e.target.value))}
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    >
                      <option value={1}>1 Month</option>
                      <option value={3}>3 Months</option>
                      <option value={6}>6 Months</option>
                      <option value={12}>12 Months</option>
                    </select>
                    <input
                      type="text"
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="Reason (optional)"
                      className="col-span-2 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleAction('activate')}
                      className="flex-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      {saving ? 'Saving...' : 'Activate'}
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleAction('extend')}
                      className="flex-1 rounded-lg bg-[#0E63C6] px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      {saving ? 'Saving...' : 'Extend'}
                    </button>
                  </div>
                </div>
              )}

              <div className="space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <History className="w-3.5 h-3.5" />
                  <span>Audit History</span>
                </div>
                {audits.length === 0 ? (
                  <p className="text-xs text-slate-400">No subscription audit history yet.</p>
                ) : (
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {audits.map((a) => (
                      <div key={a.id} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                        <div className="flex justify-between font-semibold text-slate-800">
                          <span className="uppercase">{a.action}</span>
                          <span>{a.previous_expiry_date || '—'} → {a.new_expiry_date || '—'}</span>
                        </div>
                        <div className="text-slate-500">
                          By {a.changed_by_identifier || 'System'} • {a.reason || '—'}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
