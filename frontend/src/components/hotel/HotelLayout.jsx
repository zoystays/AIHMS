import { Suspense, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { prefetchGet } from '../../services/api';
import { PageContentSkeleton } from '../common/Skeleton';
import {
  LayoutGrid,
  Building2,
  BedDouble,
  IndianRupee,
  CalendarCheck,
  Users,
  BarChart3,
  UserCog,
  LogOut,
  ArrowLeft,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

const HOTEL_NAV = [
  { label: 'Dashboard', to: '/hotel/dashboard', icon: LayoutGrid },
  { label: 'Update Rooms', to: '/hotel/update-rooms', icon: BedDouble },
  { label: 'Update Rates', to: '/hotel/update-rates', icon: IndianRupee },
  { label: 'My Property', to: '/hotel/property', icon: Building2 },
  { label: 'Rooms', to: '/hotel/rooms', icon: BedDouble },
  { label: 'Rates', to: '/hotel/rates', icon: IndianRupee },
  { label: 'Reservations', to: '/hotel/reservations', icon: CalendarCheck },
  { label: 'Guests', to: '/hotel/guests', icon: Users },
  { label: 'Reports', to: '/hotel/reports', icon: BarChart3 },
  { label: 'Profile / Settings', to: '/hotel/profile', icon: UserCog },
];

const HOTEL_PREFETCH_ROUTES = {
  '/hotel/dashboard': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/dashboard');
  },
  '/hotel/update-rooms': () => {
    import('../../pages/UpdateRoomsPage');
  },
  '/hotel/update-rates': () => {
    import('../../pages/UpdateRatesPage');
  },
  '/hotel/property': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/property');
  },
  '/hotel/rooms': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/rooms');
  },
  '/hotel/rates': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/rates');
  },
  '/hotel/reservations': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/bookings');
  },
  '/hotel/guests': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/guests');
  },
  '/hotel/reports': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/reports');
  },
  '/hotel/profile': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/profile');
  },
};

export default function HotelLayout() {
  const { user, hotelAccess, isHotelOwner, isSuperAdminHotelMode, exitHotelAccess, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [exiting, setExiting] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate(isSuperAdminHotelMode ? '/login' : '/hotel/login', { replace: true });
  };

  const handleBackToSuperAdmin = async () => {
    setExiting(true);
    try {
      await exitHotelAccess();
      navigate('/admin/hotels', { replace: true });
    } finally {
      setExiting(false);
    }
  };

  const navClass = ({ isActive }) =>
    `flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors ${
      isActive
        ? 'bg-[#0E63C6] text-white shadow-sm'
        : 'text-slate-300 hover:text-white hover:bg-white/[0.06]'
    }`;

  return (
    <div className="min-h-screen flex bg-[#F7F9FC] text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-[250px] bg-[#0F2138] text-white flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 shrink-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between px-4 pt-5 pb-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[#0E63C6] flex items-center justify-center text-white font-bold text-base">
              A
            </div>
            <div>
              <div className="text-[15px] font-bold tracking-tight leading-tight">AIHMS</div>
              <div className="text-[11px] text-slate-400">Hotel Owner Portal</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white"
            aria-label="Close sidebar"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 space-y-1 py-2">
          {HOTEL_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES[item.to]?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES[item.to]?.()}
                className={navClass}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
          {isHotelOwner && !isSuperAdminHotelMode && (
            <NavLink
              to="/hotel/staff-management"
              onClick={() => setSidebarOpen(false)}
              className={navClass}
            >
              <Users className="w-4 h-4 shrink-0" />
              <span>Staff Management</span>
            </NavLink>
          )}
        </nav>

        <div className="p-3.5 border-t border-white/10 space-y-2">
          {isSuperAdminHotelMode && (
            <button
              type="button"
              disabled={exiting}
              onClick={handleBackToSuperAdmin}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-[13px] font-semibold transition-colors cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>{exiting ? 'Returning...' : 'Back to Super Admin'}</span>
            </button>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-white/10 hover:bg-white/15 text-white text-[13px] font-semibold transition-colors cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen((p) => !p)}
              className="lg:hidden w-9 h-9 rounded-lg border border-slate-200 flex items-center justify-center text-slate-600 cursor-pointer shrink-0"
              aria-label="Toggle menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-xs font-semibold text-slate-500 truncate">
              {isSuperAdminHotelMode
                ? `${hotelAccess?.property_name || 'Hotel'} (Property #${hotelAccess?.property_id})`
                : `Assigned Property #${user?.property_id || '—'}`}
            </div>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            {isSuperAdminHotelMode && (
              <button
                type="button"
                disabled={exiting}
                onClick={handleBackToSuperAdmin}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-xs font-semibold shadow-2xs transition-colors cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Back to Super Admin</span>
              </button>
            )}
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-full bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center">
                {(user?.full_name || 'O').charAt(0).toUpperCase()}
              </div>
              <div className="hidden sm:block text-left leading-tight">
                <div className="text-[12.5px] font-semibold text-slate-900">
                  {user?.full_name || 'Hotel Admin'}
                </div>
                <div className="text-[11px] text-slate-500">
                  {isSuperAdminHotelMode ? 'Super Admin Access Mode' : 'Hotel Admin'}
                </div>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 overflow-x-hidden">
          <Suspense fallback={<PageContentSkeleton />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
