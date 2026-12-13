import { Link } from 'react-router-dom';

const BAR_COLORS = {
  green: 'bg-[#16A34A]',
  blue: 'bg-[#1D63C6]',
  orange: 'bg-[#EA580C]',
};

export default function RoomDistributionCard({ items }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5">
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h3 className="text-[15px] font-bold text-slate-900">Room Type Distribution</h3>
          <p className="text-[12px] text-slate-500 mt-0.5">
            Active categories &amp; base CP tariffs
          </p>
        </div>
        <Link
          to="/admin/update-rates"
          className="text-[12px] font-semibold text-[#1D63C6] hover:underline shrink-0"
        >
          Manage Rates
        </Link>
      </div>

      <div className="space-y-3">
        {items.map((item) => (
          <div
            key={item.id}
            className="rounded-xl border border-slate-200/90 bg-[#FAFCFF] p-3.5"
          >
            <div className="flex items-center justify-between gap-2 text-[12px]">
              <span className="font-bold tracking-wide text-slate-900 uppercase">
                {item.name}
              </span>
              <span className="text-slate-600 font-medium tabular-nums">
                <strong className="text-slate-900">{item.open}</strong> / {item.total} open
              </span>
            </div>

            <div className="mt-2.5 h-2 w-full rounded-full bg-slate-200/80 overflow-hidden">
              <div
                style={{ width: `${item.progressPct}%` }}
                className={`h-full rounded-full ${BAR_COLORS[item.color] || BAR_COLORS.blue}`}
              />
            </div>

            {item.leftTariff && (
              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-slate-500">
                <span>{item.leftTariff}</span>
                <span>{item.rightTariff}</span>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
