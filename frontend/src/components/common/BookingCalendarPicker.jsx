import { useEffect, useMemo, useRef, useState } from 'react';
import { Calendar, ChevronLeft, ChevronRight } from 'lucide-react';

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

function parseIsoDate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec((iso || '').trim());
  if (!match) {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth(), day: now.getDate() };
  }
  return {
    year: Number(match[1]),
    month: Number(match[2]) - 1,
    day: Number(match[3]),
  };
}

function toIsoDate(year, monthIndex, day) {
  const d = new Date(year, monthIndex, day);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${dd}`;
}

function shiftIsoDate(iso, deltaDays) {
  const { year, month, day } = parseIsoDate(iso);
  return toIsoDate(year, month, day + deltaDays);
}

function formatDisplayDate(iso) {
  const { year, month, day } = parseIsoDate(iso);
  const shortMonth = MONTHS[month]?.slice(0, 3) || '';
  return `${String(day).padStart(2, '0')} ${shortMonth} ${year}`;
}

export default function BookingCalendarPicker({
  value,
  onChange,
  minDate,
  maxDate,
  ariaLabel = 'Select date',
  showPrevNext = true,
}) {
  const [open, setOpen] = useState(false);
  const parsed = useMemo(() => parseIsoDate(value), [value]);
  const [viewYear, setViewYear] = useState(parsed.year);
  const [viewMonth, setViewMonth] = useState(parsed.month);
  const containerRef = useRef(null);

  useEffect(() => {
    setViewYear(parsed.year);
    setViewMonth(parsed.month);
  }, [parsed.year, parsed.month]);

  useEffect(() => {
    if (!open) return undefined;
    const handlePointerDown = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  const todayStr = useMemo(() => {
    const now = new Date();
    return toIsoDate(now.getFullYear(), now.getMonth(), now.getDate());
  }, []);

  const prevDateStr = useMemo(() => shiftIsoDate(value, -1), [value]);
  const nextDateStr = useMemo(() => shiftIsoDate(value, 1), [value]);
  const prevDisabled = Boolean(minDate && prevDateStr < minDate);
  const nextDisabled = Boolean(maxDate && nextDateStr > maxDate);

  const calendarCells = useMemo(() => {
    const firstWeekday = new Date(viewYear, viewMonth, 1).getDay();
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
    const cells = [];
    for (let i = 0; i < firstWeekday; i += 1) {
      cells.push(null);
    }
    for (let d = 1; d <= daysInMonth; d += 1) {
      cells.push(toIsoDate(viewYear, viewMonth, d));
    }
    return cells;
  }, [viewYear, viewMonth]);

  const stepMonth = (delta) => {
    const d = new Date(viewYear, viewMonth + delta, 1);
    setViewYear(d.getFullYear());
    setViewMonth(d.getMonth());
  };

  const handleSelectDate = (iso) => {
    if (minDate && iso < minDate) return;
    if (maxDate && iso > maxDate) return;
    onChange?.(iso);
    setOpen(false);
  };

  return (
    <div ref={containerRef} className="relative inline-flex items-center gap-1">
      {showPrevNext && (
        <button
          type="button"
          disabled={prevDisabled}
          onClick={() => onChange?.(prevDateStr)}
          aria-label="Previous Date"
          title="Previous Date"
          className="h-8 w-8 inline-flex items-center justify-center rounded-lg bg-white border border-slate-200 text-slate-600 hover:bg-slate-50 hover:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>
      )}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={ariaLabel}
        aria-expanded={open}
        className="h-8 inline-flex items-center gap-2 px-3 rounded-lg bg-white border border-slate-200 hover:border-[#0E63C6] text-xs font-semibold text-slate-700 transition-colors cursor-pointer"
      >
        <Calendar className="w-3.5 h-3.5 text-[#0E63C6] shrink-0" />
        <span>{formatDisplayDate(value)}</span>
      </button>

      {showPrevNext && (
        <button
          type="button"
          disabled={nextDisabled}
          onClick={() => onChange?.(nextDateStr)}
          aria-label="Next Date"
          title="Next Date"
          className="h-8 w-8 inline-flex items-center justify-center rounded-lg bg-white border border-slate-200 text-slate-600 hover:bg-slate-50 hover:text-slate-900 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer"
        >
          <ChevronRight className="w-4 h-4" />
        </button>
      )}

      {open && (
        <div
          role="dialog"
          aria-label="Booking Calendar"
          className="absolute right-0 top-full mt-2 z-50 w-72 rounded-xl bg-white border border-slate-200 shadow-lg p-3"
        >
          <div className="flex items-center justify-between mb-2.5">
            <button
              type="button"
              onClick={() => stepMonth(-1)}
              aria-label="Previous Month"
              className="p-1.5 rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <div className="text-xs font-bold text-slate-900">
              {MONTHS[viewMonth]} {viewYear}
            </div>
            <button
              type="button"
              onClick={() => stepMonth(1)}
              aria-label="Next Month"
              className="p-1.5 rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <div className="grid grid-cols-7 gap-1 text-center mb-1">
            {WEEKDAYS.map((wd) => (
              <div key={wd} className="text-[10.5px] font-semibold text-slate-400 py-1">
                {wd}
              </div>
            ))}
          </div>

          <div className="grid grid-cols-7 gap-1 text-center">
            {calendarCells.map((iso, idx) => {
              if (!iso) {
                return <div key={`empty-${idx}`} className="h-8" />;
              }
              const dayNum = Number(iso.slice(8, 10));
              const isSelected = iso === value;
              const isToday = iso === todayStr;
              const isDisabled = Boolean((minDate && iso < minDate) || (maxDate && iso > maxDate));
              return (
                <button
                  key={iso}
                  type="button"
                  disabled={isDisabled}
                  onClick={() => handleSelectDate(iso)}
                  className={`h-8 w-full rounded-lg text-xs font-semibold transition-colors ${
                    isSelected
                      ? 'bg-[#0E63C6] text-white shadow-xs'
                      : isToday
                        ? 'border border-[#0E63C6] text-[#0E63C6] hover:bg-blue-50'
                        : 'text-slate-700 hover:bg-slate-100'
                  } disabled:opacity-35 disabled:cursor-not-allowed cursor-pointer`}
                >
                  {dayNum}
                </button>
              );
            })}
          </div>

          <div className="mt-2.5 pt-2 border-t border-slate-100 flex items-center justify-between">
            <button
              type="button"
              onClick={() => handleSelectDate(todayStr)}
              className="text-[11px] font-semibold text-[#0E63C6] hover:underline cursor-pointer"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-[11px] font-medium text-slate-500 hover:text-slate-700 cursor-pointer"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
