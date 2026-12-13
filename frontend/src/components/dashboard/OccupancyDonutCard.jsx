export default function OccupancyDonutCard({ data }) {
  const { percentage, totalUnits, occupied, available, outOfOrder } = data;

  const radius = 56;
  const strokeWidth = 14;
  const circumference = 2 * Math.PI * radius;

  const occupiedRatio = totalUnits > 0 ? occupied / totalUnits : 0;
  const availableRatio = totalUnits > 0 ? available / totalUnits : 0;

  const occupiedLength = circumference * occupiedRatio;
  const availableLength = circumference * availableRatio;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col justify-between">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-[15px] font-bold text-slate-900">Room Occupancy Overview</h3>
          <p className="text-[12px] text-slate-500 mt-0.5">
            Current status across {totalUnits} total units
          </p>
        </div>
        <span className="inline-flex items-center px-2.5 py-1 rounded-md bg-[#E6F7EE] text-[#15803D] text-[11px] font-semibold shrink-0">
          Live Sync
        </span>
      </div>

      <div className="mt-6 flex flex-col sm:flex-row items-center justify-center sm:justify-between gap-6 px-2 pb-2">
        {/* Donut SVG */}
        <div className="relative w-36 h-36 flex items-center justify-center shrink-0">
          <svg className="w-full h-full -rotate-90" viewBox="0 0 144 144">
            <circle
              cx="72"
              cy="72"
              r={radius}
              fill="none"
              stroke="#E2E8F0"
              strokeWidth={strokeWidth}
            />
            {/* Available Rooms (Green) */}
            <circle
              cx="72"
              cy="72"
              r={radius}
              fill="none"
              stroke="#22C55E"
              strokeWidth={strokeWidth}
              strokeDasharray={`${availableLength} ${circumference}`}
              strokeDashoffset={-occupiedLength}
              strokeLinecap="butt"
            />
            {/* Occupied Rooms (Royal Blue) */}
            <circle
              cx="72"
              cy="72"
              r={radius}
              fill="none"
              stroke="#2E74C0"
              strokeWidth={strokeWidth}
              strokeDasharray={`${occupiedLength} ${circumference}`}
              strokeDashoffset={0}
              strokeLinecap="butt"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-[20px] font-bold text-slate-900 leading-none">
              {percentage}%
            </span>
            <span className="text-[11px] text-slate-500 mt-1">Occupied</span>
          </div>
        </div>

        {/* Legend */}
        <div className="w-full max-w-[260px] space-y-3.5">
          <div className="flex items-center justify-between text-[13px]">
            <div className="flex items-center gap-2.5 text-slate-600">
              <span className="w-2.5 h-2.5 rounded-full bg-[#2E74C0] shrink-0" />
              <span>Occupied Rooms</span>
            </div>
            <span className="font-bold text-slate-900 tabular-nums">{occupied}</span>
          </div>

          <div className="flex items-center justify-between text-[13px]">
            <div className="flex items-center gap-2.5 text-slate-600">
              <span className="w-2.5 h-2.5 rounded-full bg-[#22C55E] shrink-0" />
              <span>Available Rooms</span>
            </div>
            <span className="font-bold text-slate-900 tabular-nums">{available}</span>
          </div>

          <div className="flex items-center justify-between text-[13px]">
            <div className="flex items-center gap-2.5 text-slate-600">
              <span className="w-2.5 h-2.5 rounded-full bg-slate-300 shrink-0" />
              <span>Out of Order</span>
            </div>
            <span className="font-bold text-slate-900 tabular-nums">{outOfOrder}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
