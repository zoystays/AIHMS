import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search, X } from 'lucide-react';

export default function MealPlanMultiSelect({
  options = [],
  selectedPlans = [],
  onToggle,
  onRemove,
  onClearAll,
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef(null);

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

  const selectedCodes = useMemo(
    () => new Set((selectedPlans || []).map((p) => p.rate_type_code)),
    [selectedPlans]
  );

  const filteredOptions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter(
      (opt) =>
        opt.code.toLowerCase().includes(q) ||
        opt.name.toLowerCase().includes(q) ||
        opt.description.toLowerCase().includes(q)
    );
  }, [options, query]);

  const optionByCode = useMemo(() => {
    const map = new Map();
    for (const opt of options) {
      map.set(opt.code, opt);
    }
    return map;
  }, [options]);

  return (
    <div ref={containerRef} className="relative">
      <div
        role="button"
        tabIndex={0}
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={() => setOpen((prev) => !prev)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setOpen((prev) => !prev);
          }
        }}
        className={`min-h-10 w-full px-3 py-1.5 bg-white border rounded-md flex items-center justify-between gap-2 cursor-pointer transition-colors ${
          open
            ? 'border-[#0E63C6] ring-2 ring-[#0E63C6]/20'
            : 'border-slate-300 hover:border-slate-400'
        }`}
      >
        <div className="flex flex-wrap items-center gap-1 flex-1 min-w-0">
          {(selectedPlans || []).length === 0 ? (
            <span className="text-[13px] text-slate-400 truncate">
              Select meal plans...
            </span>
          ) : (
            selectedPlans.map((rp) => (
              <span
                key={rp.rate_type_code}
                title={optionByCode.get(rp.rate_type_code)?.name || rp.rate_type_code}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[#EBF3FF] text-[#0E63C6] border border-[#C7DCFF] text-[11px] font-semibold"
              >
                <span>{rp.rate_type_code}</span>
                <button
                  type="button"
                  aria-label={`Remove ${rp.rate_type_code}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemove(rp.rate_type_code);
                  }}
                  className="p-0.5 rounded hover:bg-[#D5E6FF] text-[#0E63C6] cursor-pointer"
                >
                  <X className="w-2.5 h-2.5" />
                </button>
              </span>
            ))
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {(selectedPlans || []).length > 0 && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onClearAll();
              }}
              className="text-[11px] font-semibold text-slate-500 hover:text-red-600 px-1.5 py-0.5 rounded hover:bg-slate-100 cursor-pointer"
            >
              Clear
            </button>
          )}
          <ChevronDown
            className={`w-4 h-4 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
          />
        </div>
      </div>

      {open && (
        <div className="absolute left-0 min-w-[270px] w-full mt-1 z-50 bg-white border border-slate-300 rounded-md shadow-xl overflow-hidden">
          <div className="p-2 border-b border-slate-100 bg-slate-50 flex items-center gap-2">
            <Search className="w-3.5 h-3.5 text-slate-400 shrink-0" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onClick={(e) => e.stopPropagation()}
              placeholder="Search meal plan (e.g. EP, CP, Breakfast)..."
              className="w-full text-xs bg-transparent text-slate-800 placeholder:text-slate-400 focus:outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setQuery('');
                }}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <ul role="listbox" aria-multiselectable="true" className="max-h-60 overflow-y-auto divide-y divide-slate-100">
            {filteredOptions.length === 0 ? (
              <li className="px-3 py-3 text-xs text-slate-500 text-center">
                No meal plans match &ldquo;{query}&rdquo;.
              </li>
            ) : (
              filteredOptions.map((opt) => {
                const isSelected = selectedCodes.has(opt.code);
                return (
                  <li key={opt.code}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggle(opt);
                      }}
                      className={`w-full px-3 py-2 text-left flex items-center justify-between gap-3 transition-colors cursor-pointer ${
                        isSelected ? 'bg-[#F4F8FF]' : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-slate-900">
                          {opt.code} — {opt.name}
                        </div>
                        <div className="text-[11px] text-slate-500 truncate">{opt.description}</div>
                      </div>
                      <span
                        className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                          isSelected
                            ? 'bg-[#0E63C6] border-[#0E63C6] text-white'
                            : 'border-slate-300 bg-white'
                        }`}
                      >
                        {isSelected && <Check className="w-3 h-3" />}
                      </span>
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
