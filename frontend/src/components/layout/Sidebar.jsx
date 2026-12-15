import { memo, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { prefetchGet } from '../../services/api';
import {
  LayoutGrid,
  Building2,
  CalendarCheck,
  BedDouble,
  Layers,
  History,
  Users,
  Settings,
  HelpCircle,
  ChevronRight,
  ChevronDown,
  X,
  SlidersHorizontal,
} from 'lucide-react';

const ACTIVE_PROPERTY = {
  code: 'SA',
  name: 'AIHMS SUPER ADMIN',
  cityUpper: 'MULTI-PROPERTY',
};

const PRIMARY_NAV = [
  { label: 'Dashboard', to: '/admin/dashboard', icon: LayoutGrid },
  { label: 'Hotels', to: '/admin/hotels', icon: Building2 },
  { label: 'Reservations', to: '/admin/bookings', icon: CalendarCheck },
  { label: 'Rooms', to: '/admin/rooms', icon: BedDouble },
];

const CHANNEL_MANAGER_NAV = [
  { label: 'Live Bookings', to: '/admin/bookings', icon: Layers },
  { label: 'Logs', to: '/admin/logs', icon: History },
];

const ADMIN_PREFETCH_ROUTES = {
  '/admin/dashboard': () => {
    import('../../pages/DashboardPage');
    prefetchGet('/super-admin/dashboard');
  },
  '/admin/hotels': () => {
    import('../../pages/HotelsPage');
    prefetchGet('/super-admin/hotels?search=&status_filter=all&page=1&page_size=20');
  },
  '/admin/bookings': () => {
    import('../../pages/BookingsPage');
    prefetchGet('/super-admin/bookings?status_filter=all&search=&page=1&page_size=20');
  },
  '/admin/rooms': () => {
    import('../../pages/RoomsPage');
  },
  '/admin/logs': () => {
    import('../../pages/LogsPage');
  },
  '/admin/users': () => {
    import('../../pages/UsersPage');
    prefetchGet('/auth/users');
  },
  '/admin/settings': () => {
    import('../../pages/SettingsPage');
  },
};

function prefetchAdminRoute(path) {
  ADMIN_PREFETCH_ROUTES[path]?.();
}

const Sidebar = memo(function Sidebar({ isOpen, onClose, onPayNowClick }) {
  const [channelOpen, setChannelOpen] = useState(true);
  const [myAihmsOpen, setMyAihmsOpen] = useState(true);

  const navLinkClass = ({ isActive }) =>
    `flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors ${
      isActive
        ? 'bg-[#0E63C6] text-white shadow-sm'
        : 'text-slate-300 hover:text-white hover:bg-white/[0.06]'
    }`;

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-[250px] bg-[#0F2138] text-white flex flex-col transition-transform duration-200 ease-out lg:static lg:translate-x-0 shrink-0 ${
          isOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between px-4 pt-5 pb-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[#0E63C6] flex items-center justify-center text-white font-bold text-base shadow-sm">
              A
            </div>
            <div>
              <div className="text-[15px] font-bold tracking-tight leading-tight">AIHMS</div>
              <div className="text-[11px] text-slate-400 leading-tight mt-0.5">
                Hotel PMS &amp; RMS
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10"
            aria-label="Close sidebar"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Active Property Selector Card */}
        <div className="px-3.5 pb-4">
          <div className="rounded-lg bg-[#1C314D] border border-white/[0.07] px-3 py-2.5 flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-md bg-white text-[#0F2138] font-bold text-xs flex items-center justify-center shrink-0">
              {ACTIVE_PROPERTY.code}
            </div>
            <div className="min-w-0">
              <div className="text-[11.5px] font-bold tracking-wide text-white truncate">
                {ACTIVE_PROPERTY.name}
              </div>
              <div className="text-[10px] text-slate-400 tracking-wider uppercase truncate">
                {ACTIVE_PROPERTY.cityUpper}
              </div>
            </div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto sidebar-scroll px-3 space-y-1">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.label}
                to={item.to}
                onClick={onClose}
                onMouseEnter={() => prefetchAdminRoute(item.to)}
                onFocus={() => prefetchAdminRoute(item.to)}
                className={navLinkClass}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}

          <div className="my-3 border-t border-white/10" />

          {/* Channel Manager & RMS Section (Matching Reference UI) */}
          <button
            type="button"
            onClick={() => setChannelOpen((prev) => !prev)}
            className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
          >
            <span className="flex items-center gap-2">
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Channel Manager &amp; RMS</span>
            </span>
            <ChevronDown
              className={`w-3.5 h-3.5 transition-transform ${channelOpen ? 'rotate-0' : '-rotate-90'}`}
            />
          </button>

          {channelOpen && (
            <div className="space-y-1 pt-0.5">
              {CHANNEL_MANAGER_NAV.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.label}
                    to={item.to}
                    onClick={onClose}
                    onMouseEnter={() => prefetchAdminRoute(item.to)}
                    onFocus={() => prefetchAdminRoute(item.to)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 px-3 py-2 rounded-lg text-[12.5px] font-medium transition-colors ${
                        isActive
                          ? 'bg-[#0E63C6] text-white shadow-sm'
                          : 'text-slate-300 hover:text-white hover:bg-white/[0.06]'
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          )}

          <div className="my-3 border-t border-white/10" />

          {/* My AIHMS Section */}
          <button
            type="button"
            onClick={() => setMyAihmsOpen((prev) => !prev)}
            className="w-full flex items-center justify-between px-3 py-2 text-[12.5px] font-medium text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            <span className="flex items-center gap-2.5">
              <Users className="w-4 h-4 text-slate-400" />
              <span>My AIHMS</span>
            </span>
            <ChevronRight
              className={`w-3.5 h-3.5 transition-transform ${myAihmsOpen ? 'rotate-90' : ''}`}
            />
          </button>

          {myAihmsOpen && (
            <div className="space-y-1 pt-0.5">
              <NavLink
                to="/admin/users"
                onClick={onClose}
                onMouseEnter={() => prefetchAdminRoute('/admin/users')}
                onFocus={() => prefetchAdminRoute('/admin/users')}
                className={navLinkClass}
              >
                <Users className="w-4 h-4 shrink-0" />
                <span>Users &amp; RBAC</span>
              </NavLink>
              <NavLink
                to="/admin/settings"
                onClick={onClose}
                onMouseEnter={() => prefetchAdminRoute('/admin/settings')}
                onFocus={() => prefetchAdminRoute('/admin/settings')}
                className={navLinkClass}
              >
                <Settings className="w-4 h-4 shrink-0" />
                <span>Settings</span>
              </NavLink>
            </div>
          )}
        </nav>

        {/* Bottom Support */}
        <div className="p-3.5 border-t border-white/10">
          <button
            type="button"
            onClick={onPayNowClick}
            className="w-full flex items-center gap-2.5 px-2 py-1.5 text-[12px] text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            <HelpCircle className="w-4 h-4 text-slate-400" />
            <span>Help &amp; Support</span>
          </button>
        </div>
      </aside>
    </>
  );
});

export default Sidebar;
