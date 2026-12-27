import { Link } from 'react-router-dom';
import { Clock } from 'lucide-react';

export default function HotelSectionPlaceholderPage({
  title,
  description = 'This section is currently a navigation placeholder and is not yet integrated.',
  backTo = '/property/dashboard',
  backLabel = 'Back to Dashboard',
}) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-8 max-w-2xl">
      <div className="flex items-start gap-3">
        <div className="p-2.5 rounded-lg bg-amber-50 text-amber-600 shrink-0">
          <Clock className="w-5 h-5" />
        </div>
        <div>
          <h1 className="text-lg font-semibold text-gray-900">{title}</h1>
          <p className="text-sm text-gray-600 mt-1">{description}</p>
          <Link
            to={backTo}
            className="inline-flex items-center mt-4 px-3.5 py-2 text-xs font-semibold text-blue-600 bg-blue-50 hover:bg-blue-100 rounded-lg"
          >
            {backLabel}
          </Link>
        </div>
      </div>
    </div>
  );
}
