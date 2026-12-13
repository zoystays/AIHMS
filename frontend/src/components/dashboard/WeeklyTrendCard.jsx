export default function WeeklyTrendCard({ data }) {
  const { rangeLabel, peakLabel, days } = data;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col justify-between">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-[15px] font-bold text-slate-900">Weekly Stay Trend</h3>
          <p className="text-[12px] text-slate-500 mt-0.5">{rangeLabel}</p>
        </div>
        <span className="text-[11.5px] font-medium text-slate-500">{peakLabel}</span>
      </div>

      {/* Bar Chart */}
      <div className="mt-6 pt-4">
        <div className="grid grid-cols-7 gap-2 sm:gap-4 items-end h-40">
          {days.map((day) => {
            const barHeight = Math.max(18, Math.round((day.value / 100) * 145));
            return (
              <div key={day.date} className="flex flex-col items-center justify-end h-full">
                <span className="text-[11px] font-semibold text-slate-600 mb-1.5 tabular-nums">
                  {day.value}%
                </span>
                <div
                  style={{ height: `${barHeight}px` }}
                  className={`w-full max-w-[34px] rounded-t-md transition-all ${
                    day.isPeak
                      ? 'bg-gradient-to-b from-[#34D399] to-[#22C55E]'
                      : 'bg-gradient-to-b from-[#3B82F6] to-[#2563EB]'
                  }`}
                  title={`${day.date}: ${day.value}% occupancy`}
                />
                <span className="mt-2.5 text-[11px] font-medium text-slate-600 whitespace-nowrap">
                  {day.date}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
