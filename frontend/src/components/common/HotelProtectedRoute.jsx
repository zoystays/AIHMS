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
    if (isAuthenticated) {
      return <Navigate to="/admin/hotels" replace />;
    }
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (
    !isSuperAdminHotelMode &&
    user?.subscription &&
    user.subscription.is_active === false &&
    location.pathname !== '/property/subscription-notice'
  ) {
    return <Navigate to="/property/subscription-notice" replace />;
  }

  return <Outlet />;
}
