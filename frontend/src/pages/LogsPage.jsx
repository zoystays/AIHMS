import { useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { History } from 'lucide-react';
import { adminApi } from '../services/api';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import StatusBadge from '../components/common/StatusBadge';

export default function LogsPage() {
  const { searchQuery = '' } = useOutletContext() || {};
  const debouncedSearch = useDebouncedValue(searchQuery, 250);
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    adminApi
      .getLogs({ search: debouncedSearch, page, pageSize: 20 })
      .then((res) => {
        if (!cancelled) {
          setLogs(res?.logs || []);
          setTotal(res?.total || 0);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Failed to load audit logs.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [debouncedSearch, page]);

  const totalPages = Math.max(1, Math.ceil(total / 20));

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">Audit Logs</h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            {total} rate publish log(s) from the live database
          </p>
        </div>

        {totalPages > 1 && (
          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 disabled:opacity-50 cursor-pointer"
            >
              Prev
            </button>
            <span className="text-slate-600 font-medium">
              Page {page} of {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 disabled:opacity-50 cursor-pointer"
            >
              Next
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse min-w-[740px]">
            <thead>
              <tr className="border-b border-slate-200 bg-[#F8FAFC] text-[11.5px] font-semibold text-slate-500 uppercase tracking-wider">
                <th className="py-3 px-4">Log ID</th>
                <th className="py-3 px-4">Property</th>
                <th className="py-3 px-4">Action Summary</th>
                <th className="py-3 px-4">Module</th>
                <th className="py-3 px-4">Updated</th>
                <th className="py-3 px-4">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-[13px]">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-sm text-slate-500">
                    Loading audit logs...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-sm text-slate-500">
                    No audit logs found.
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4 font-mono text-xs text-slate-500">
                      <span className="inline-flex items-center gap-1.5">
                        <History className="w-3.5 h-3.5 text-slate-400" />#{log.id}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-medium text-slate-800">{log.property_name}</td>
                    <td className="py-3.5 px-4 text-slate-700">{log.summary}</td>
                    <td className="py-3.5 px-4">
                      <StatusBadge label={log.module} variant={log.moduleVariant || 'blue'} />
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-slate-800">
                      {log.updated_count} items
                    </td>
                    <td className="py-3.5 px-4 text-xs text-slate-500 font-mono">
                      {log.published_at}
                    </td>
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
