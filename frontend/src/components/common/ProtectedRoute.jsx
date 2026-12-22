import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

export default function ProtectedRoute() {
  const { isAuthenticated, authLoading, user } = useAuth();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC]">
        <div className="text-center space-y-2">
          <div className="w-9 h-9 mx-auto rounded-lg bg-[#0E63C6] text-white font-bold flex items-center justify-center animate-pulse">
            A
          </div>
          <p className="text-xs font-medium text-slate-500">Verifying Super Admin session...</p>
        </div>
      </div>
    );
  }

  const role = user?.role;
  const isAllowed =
    role === 'SUPER_ADMIN' || role === 'super_admin' || role === 'ADMIN' || role === 'admin';

  if (!isAuthenticated || !isAllowed) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}
