import { Suspense, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  LayoutGrid,
  BedDouble,
  IndianRupee,
  CalendarCheck,
  Users,
  BarChart3,
  LogOut,
  Menu,
  X,
} from 'lucide-react';
import { useHotelStaffAuth } from '../../context/HotelStaffAuthContext';
import { PageContentSkeleton } from '../common/Skeleton';

const HOTEL_STAFF_NAV = [
  { label: 'Dashboard', to: '/property/staff/dashboard', icon: LayoutGrid, perm: 'dashboard.view' },
  { label: 'Update Rooms', to: '/property/staff/update-rooms', icon: BedDouble, perm: 'rooms.view' },
  { label: 'Update Rates', to: '/property/staff/update-rates', icon: IndianRupee, perm: 'rates.view' },
  { label: 'Reservations', to: '/property/staff/reservations', icon: CalendarCheck, perm: 'reservations.view' },
  { label: 'Guests', to: '/property/staff/guests', icon: Users, perm: 'guests.view' },
  { label: 'Reports', to: '/property/staff/reports', icon: BarChart3, perm: 'reports.view' },
];

export default function HotelStaffLayout() {
  const { staffUser, hasPermission, logout } = useHotelStaffAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const visibleNav = HOTEL_STAFF_NAV.filter((item) => hasPermission(item.perm));

  const handleLogout = async () => {
    await logout();
    navigate('/property/login', { replace: true });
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
              <div className="text-[11px] text-slate-400">Hotel Staff Portal</div>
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
          {visibleNav.length === 0 ? (
            <div className="px-3 py-2 text-xs text-slate-400">No modules assigned.</div>
          ) : (
            visibleNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setSidebarOpen(false)}
                  className={navClass}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })
          )}
        </nav>

        <div className="p-3.5 border-t border-white/10">
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-[12.5px] font-medium text-slate-300 hover:text-white hover:bg-white/[0.06] cursor-pointer"
          >
            <LogOut className="w-4 h-4" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen((p) => !p)}
              className="lg:hidden w-9 h-9 rounded-lg border border-slate-200 flex items-center justify-center text-slate-600"
              aria-label="Toggle navigation"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div>
              <div className="text-xs font-bold text-slate-900">
                {staffUser?.property_name || 'Assigned Property'}
              </div>
              <div className="text-[11px] text-slate-500">
                Role: {staffUser?.role?.name || 'Hotel Staff'}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center">
              {(staffUser?.full_name || 'S').charAt(0).toUpperCase()}
            </div>
            <div className="hidden sm:block text-left leading-tight">
              <div className="text-[12.5px] font-semibold text-slate-900">
                {staffUser?.full_name || 'Hotel Staff'}
              </div>
              <div className="text-[11px] text-slate-500">{staffUser?.email}</div>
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
