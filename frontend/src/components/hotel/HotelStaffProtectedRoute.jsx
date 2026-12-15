import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useHotelStaffAuth } from '../../context/HotelStaffAuthContext';

export default function HotelStaffProtectedRoute() {
  const { isAuthenticated, authLoading } = useHotelStaffAuth();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC]">
        <div className="text-center space-y-3">
          <div className="w-10 h-10 rounded-xl bg-[#0E63C6] text-white font-bold text-lg flex items-center justify-center mx-auto animate-pulse">
            H
          </div>
          <p className="text-xs font-medium text-slate-500">Verifying Hotel Staff session...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/hotel/staff/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}
