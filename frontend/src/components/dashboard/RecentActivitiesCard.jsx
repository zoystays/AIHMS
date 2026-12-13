import { Link } from 'react-router-dom';
import StatusBadge from '../common/StatusBadge';

export default function RecentActivitiesCard({ activities }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col">
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h3 className="text-[15px] font-bold text-slate-900">Recent Activities</h3>
          <p className="text-[12px] text-slate-500 mt-0.5">
            Latest channel manager updates &amp; PMS logs
          </p>
        </div>
        <Link
          to="/admin/logs"
          className="text-[12px] font-semibold text-[#1D63C6] hover:underline shrink-0"
        >
          View Logs
        </Link>
      </div>

      <div className="overflow-x-auto -mx-5 px-5">
        <table className="w-full text-left border-collapse min-w-[460px]">
          <thead>
            <tr className="border-b border-slate-100 text-[11.5px] font-medium text-slate-500">
              <th className="pb-2.5 pr-3 font-medium">Action</th>
              <th className="pb-2.5 px-3 font-medium">Module</th>
              <th className="pb-2.5 pl-3 text-right font-medium">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-[12.5px]">
            {activities.map((item) => (
              <tr key={item.id} className="hover:bg-slate-50/70 transition-colors">
                <td className="py-3.5 pr-3 text-slate-700 leading-snug">{item.action}</td>
                <td className="py-3.5 px-3">
                  <StatusBadge label={item.module} variant={item.moduleVariant} />
                </td>
                <td className="py-3.5 pl-3 text-right text-slate-500 whitespace-nowrap">
                  {item.time}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
