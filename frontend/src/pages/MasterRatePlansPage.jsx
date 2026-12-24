import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, AlertCircle, Layers, Info } from 'lucide-react';
import { hotelOwnerApi } from '../services/api';

export default function MasterRatePlansPage() {
  const [ratePlans, setRatePlans] = useState([]);
  const [source, setSource] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadMasterRatePlans = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await hotelOwnerApi.getMasterRatePlans();
      setRatePlans(Array.isArray(res?.rate_plans) ? res.rate_plans : []);
      setSource(res?.source || '');
      if (res?.error) {
        setError(`External API notice: ${res.error}`);
      }
    } catch (err) {
      setError(err?.message || 'Failed to load master rate plans.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMasterRatePlans();
  }, [loadMasterRatePlans]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <Layers className="w-5 h-5 text-blue-600" />
            <span>Master Rate Plans</span>
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Centralized master rate plan definitions fetched from the external AIHMS API.
          </p>
        </div>
        <button
          type="button"
          onClick={loadMasterRatePlans}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60 cursor-pointer"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-800">
        <Info className="w-4 h-4 mt-0.5 shrink-0" />
        <span>
          Read-only view: the external endpoint currently supports GET listing only. Source:{' '}
          <strong className="font-semibold">{source || 'external'}</strong>.
        </span>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="rounded-xl border border-gray-200 bg-white shadow-xs overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-600 uppercase tracking-wider">
              <th className="px-5 py-3">Rate Plan ID</th>
              <th className="px-5 py-3">Code</th>
              <th className="px-5 py-3">Rate Plan Name</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 text-sm text-gray-800">
            {loading && ratePlans.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-5 py-8 text-center text-gray-500">
                  Loading master rate plans...
                </td>
              </tr>
            ) : ratePlans.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-5 py-8 text-center text-gray-500">
                  No master rate plans returned.
                </td>
              </tr>
            ) : (
              ratePlans.map((rp) => (
                <tr key={rp.rate_plan_code} className="hover:bg-gray-50/60">
                  <td className="px-5 py-3 font-mono text-xs text-gray-600">
                    {rp.rate_plan_id || '-'}
                  </td>
                  <td className="px-5 py-3">
                    <span className="inline-flex items-center rounded-md bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700 border border-blue-200">
                      {rp.rate_plan_code}
                    </span>
                  </td>
                  <td className="px-5 py-3 font-medium text-gray-900">{rp.rate_plan_name}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
