import { BedDouble, Building2, CheckCircle2, Bed, IndianRupee, PieChart, Users } from 'lucide-react';

const VARIANT_STYLES = {
  default: {
    card: 'bg-white border-slate-200',
    title: 'text-[#1D63C6]',
    iconColor: 'text-[#1D63C6]',
    Icon: BedDouble,
  },
  blue: {
    card: 'bg-white border-slate-200',
    title: 'text-[#1D63C6]',
    iconColor: 'text-[#1D63C6]',
    Icon: Building2,
  },
  green: {
    card: 'bg-[#EAF9F0] border-[#C6F0D8]',
    title: 'text-[#15803D]',
    iconColor: 'text-[#16A34A]',
    Icon: CheckCircle2,
  },
  orange: {
    card: 'bg-[#FDF2EA] border-[#FCD9BD]',
    title: 'text-[#C2410C]',
    iconColor: 'text-[#EA580C]',
    Icon: Bed,
  },
  purple: {
    card: 'bg-[#F6EEFC] border-[#E9D5FF]',
    title: 'text-[#7E22CE]',
    iconColor: 'text-[#9333EA]',
    Icon: PieChart,
  },
  indigo: {
    card: 'bg-[#EEF2FF] border-[#C7D2FE]',
    title: 'text-[#4338CA]',
    iconColor: 'text-[#4F46E5]',
    Icon: Users,
  },
  emerald: {
    card: 'bg-[#ECFDF5] border-[#A7F3D0]',
    title: 'text-[#047857]',
    iconColor: 'text-[#059669]',
    Icon: IndianRupee,
  },
};

export default function KpiCard({ label, value, subtitle, variant = 'default' }) {
  const style = VARIANT_STYLES[variant] || VARIANT_STYLES.default;
  const Icon = style.Icon;

  return (
    <div
      className={`rounded-xl border p-4 sm:p-5 transition-shadow hover:shadow-sm ${style.card}`}
    >
      <div className="flex items-start justify-between gap-3">
        <span className={`text-[12.5px] font-semibold ${style.title}`}>{label}</span>
        <div className="w-9 h-9 rounded-lg bg-white border border-black/[0.05] shadow-2xs flex items-center justify-center shrink-0">
          <Icon className={`w-4 h-4 ${style.iconColor}`} />
        </div>
      </div>

      <div className="mt-2 text-[28px] font-bold tracking-tight text-slate-900 leading-tight">
        {value}
      </div>
      <div className="mt-1.5 text-[12px] text-slate-500">{subtitle}</div>
    </div>
  );
}
