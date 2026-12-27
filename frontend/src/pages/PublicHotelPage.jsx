import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Building2, MapPin } from 'lucide-react';
import { publicOnboardingApi } from '../services/api';

export default function PublicHotelPage() {
  const { slug } = useParams();
  const [hotel, setHotel] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    publicOnboardingApi
      .getHotelBySlug(slug)
      .then((res) => {
        if (!cancelled) {
          setHotel(res);
          setError('');
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || 'Hotel not found.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  return (
    <div className="min-h-screen bg-[#F7F9FC] flex items-center justify-center p-6">
      <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200 p-7 text-center space-y-4 shadow-xs">
        {loading ? (
          <p className="text-xs text-slate-500">Loading hotel page...</p>
        ) : error || !hotel ? (
          <>
            <Building2 className="w-10 h-10 text-slate-300 mx-auto" />
            <h1 className="text-lg font-bold text-slate-900">Hotel Not Found</h1>
            <p className="text-xs text-slate-500">{error || 'Invalid hotel URL.'}</p>
            <Link
              to="/property/login"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-[#0E63C6] text-white text-xs font-semibold"
            >
              Hotel Owner Login
            </Link>
          </>
        ) : (
          <>
            <div className="w-12 h-12 rounded-xl bg-[#0F2138] text-white font-bold text-lg flex items-center justify-center mx-auto">
              {(hotel.name || 'H').charAt(0).toUpperCase()}
            </div>
            <div>
              <span className="inline-block px-2.5 py-0.5 rounded-full bg-blue-50 text-[#0E63C6] text-[11px] font-semibold mb-2">
                {hotel.category || 'Hotel'}
              </span>
              <h1 className="text-xl font-bold text-slate-900">{hotel.name}</h1>
              <p className="text-xs text-slate-500 mt-1 inline-flex items-center gap-1 justify-center">
                <MapPin className="w-3.5 h-3.5 text-slate-400" />
                <span>
                  {hotel.city}
                  {hotel.state ? `, ${hotel.state}` : ''}
                </span>
              </p>
            </div>
            <div className="pt-2">
              <Link
                to="/property/login"
                className="inline-flex items-center justify-center px-4 py-2.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] text-white text-xs font-semibold"
              >
                Hotel Admin Portal Login
              </Link>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
