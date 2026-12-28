import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

const ADMIN_ROUTE_PERMISSIONS = [
  { prefix: '/admin/dashboard', perm: 'dashboard.view' },
  { prefix: '/admin/hotels', perm: 'hotels.view' },
  { prefix: '/admin/rooms', perm: 'rooms.view' },
  { prefix: '/admin/bookings', perm: 'bookings.view' },
  { prefix: '/admin/users', perm: 'users.view' },
  { prefix: '/admin/sub-users', perm: 'sub_users.view' },
  { prefix: '/admin/master/rate-plans', perm: 'master.rate_plans.view' },
  { prefix: '/admin/logs', perm: 'logs.view' },
  { prefix: '/admin/settings', perm: 'settings.view' },
];

function getRequiredPermission(pathname) {
  const match = ADMIN_ROUTE_PERMISSIONS.find(
    (entry) => pathname === entry.prefix || pathname.startsWith(`${entry.prefix}/`)
  );
  return match ? match.perm : null;
}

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

  const role = String(user?.role || '').toUpperCase();
  const isSuperAdmin = role === 'SUPER_ADMIN';
  const isAdmin = role === 'ADMIN';

  if (!isAuthenticated || (!isSuperAdmin && !isAdmin)) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (isAdmin) {
    const requiredPerm = getRequiredPermission(location.pathname);
    const perms = Array.isArray(user?.permissions) ? user.permissions : [];
    if (requiredPerm && !perms.includes(requiredPerm)) {
      return (
        <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC] p-6">
          <div className="max-w-md w-full bg-white rounded-xl border border-slate-200 p-6 text-center space-y-2">
            <h1 className="text-base font-bold text-slate-900">Access Denied</h1>
            <p className="text-xs text-slate-600">
              You do not have permission ({requiredPerm}) to access this page.
            </p>
          </div>
        </div>
      );
    }
  }

  return <Outlet />;
}
