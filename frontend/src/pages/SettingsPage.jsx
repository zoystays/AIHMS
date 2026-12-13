import { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { adminApi } from '../services/api';

export default function SettingsPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    propertyName: '',
    city: '',
    state: '',
    countryCode: 'IN',
    currency: 'INR',
    timezone: 'Asia/Kolkata',
    showOtaBreakup: true,
    delinkBaseRate: false,
  });

  useEffect(() => {
    let cancelled = false;
    adminApi
      .getSettings()
      .then((res) => {
        if (cancelled || !res) return;
        const h = res.hotel || {};
        setForm({
          propertyName: h.name || '',
          city: h.city || '',
          state: h.state || '',
          countryCode: h.country_code || 'IN',
          currency: h.currency || 'INR',
          timezone: h.timezone || 'Asia/Kolkata',
          showOtaBreakup: Boolean(res.bookings?.show_ota_breakup ?? true),
          delinkBaseRate: Boolean(res.rateplan_config?.delink_base_rate ?? false),
        });
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Failed to load settings.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSaved(false);
    try {
      await adminApi.saveHotelSettings({
        name: form.propertyName,
        city: form.city,
        state: form.state,
        country_code: form.countryCode,
        currency: form.currency,
        timezone: form.timezone,
      });
      await adminApi.saveBookingsSettings(form.showOtaBreakup);
      await adminApi.saveRateplanConfig(form.delinkBaseRate);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (err) {
      setError(err?.message || 'Failed to save settings.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Settings</h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">
          Live HotelSetting configuration persisted via FastAPI `/api/settings`
        </p>
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {saved && (
        <div className="rounded-lg bg-[#E6F7EE] border border-[#C6F0D8] px-4 py-2.5 text-xs font-semibold text-[#15803D]">
          Settings saved to database successfully.
        </div>
      )}

      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
          Loading settings...
        </div>
      ) : (
        <form
          onSubmit={handleSave}
          className="bg-white rounded-xl border border-slate-200 p-6 space-y-5"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Property Name
              </label>
              <input
                type="text"
                value={form.propertyName}
                onChange={(e) => setForm({ ...form, propertyName: e.target.value })}
                className="w-full px-3.5 py-2 text-sm bg-[#F8FAFC] border border-slate-200 rounded-lg"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">City</label>
              <input
                type="text"
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                className="w-full px-3.5 py-2 text-sm bg-[#F8FAFC] border border-slate-200 rounded-lg"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">Currency</label>
              <select
                value={form.currency}
                onChange={(e) => setForm({ ...form, currency: e.target.value })}
                className="w-full px-3.5 py-2 text-sm bg-[#F8FAFC] border border-slate-200 rounded-lg"
              >
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="EUR">EUR (€)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">Timezone</label>
              <input
                type="text"
                value={form.timezone}
                onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                className="w-full px-3.5 py-2 text-sm bg-[#F8FAFC] border border-slate-200 rounded-lg"
              />
            </div>
          </div>

          <div className="space-y-2.5 pt-1">
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={form.showOtaBreakup}
                onChange={(e) => setForm({ ...form, showOtaBreakup: e.target.checked })}
                className="w-4 h-4 rounded border-slate-300 text-[#0E63C6]"
              />
              <span className="text-xs font-medium text-slate-700">
                Show OTA commission &amp; tax breakup on Live Bookings
              </span>
            </label>

            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={form.delinkBaseRate}
                onChange={(e) => setForm({ ...form, delinkBaseRate: e.target.checked })}
                className="w-4 h-4 rounded border-slate-300 text-[#0E63C6]"
              />
              <span className="text-xs font-medium text-slate-700">
                Delink derived rate plans from base rate
              </span>
            </label>
          </div>

          <div className="pt-2 border-t border-slate-100 flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-[13px] font-semibold shadow-xs cursor-pointer"
            >
              <Save className="w-4 h-4" />
              <span>{saving ? 'Saving...' : 'Save Changes'}</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
