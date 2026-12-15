import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

export default function HotelProtectedRoute() {
  const { user, canAccessHotelPortal, isAuthenticated, isSuperAdminHotelMode, authLoading } = useAuth();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC]">
        <div className="text-center space-y-2">
          <div className="w-9 h-9 mx-auto rounded-lg bg-[#0E63C6] text-white font-bold flex items-center justify-center animate-pulse">
            A
          </div>
          <p className="text-xs font-medium text-slate-500">Verifying Hotel Admin session...</p>
        </div>
      </div>
    );
  }

  if (!canAccessHotelPortal) {
    if (isAuthenticated && !isSuperAdminHotelMode) {
      return <Navigate to="/admin/hotels" replace />;
    }
    return <Navigate to="/hotel/login" replace state={{ from: location }} />;
  }

  if (
    user?.role === 'hotel_owner' &&
    user?.must_change_password &&
    location.pathname !== '/hotel/change-password'
  ) {
    return <Navigate to="/hotel/change-password" replace />;
  }

  return <Outlet />;
}
