const VARIANT_CLASSES = {
  blue: 'bg-[#EBF3FF] text-[#1D63C6]',
  green: 'bg-[#E6F7EE] text-[#15803D]',
  purple: 'bg-[#F3E8FF] text-[#7E22CE]',
  orange: 'bg-[#FFF1E6] text-[#C2410C]',
  gray: 'bg-[#F1F5F9] text-[#475569]',
  red: 'bg-[#FEE2E2] text-[#B91C1C]',
};

export default function StatusBadge({ label, variant = 'gray' }) {
  const cls = VARIANT_CLASSES[variant] || VARIANT_CLASSES.gray;
  return (
    <span
      className={`inline-flex items-center px-2.5 py-1 rounded-md text-[11px] font-semibold leading-none whitespace-nowrap ${cls}`}
    >
      {label}
    </span>
  );
}
