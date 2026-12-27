import { memo, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { prefetchGet } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import {
  LayoutGrid,
  Building2,
  BedDouble,
  Layers,
  History,
  Users,
  Settings,
  HelpCircle,
  ChevronDown,
  X,
  SlidersHorizontal,
} from 'lucide-react';

const PRIMARY_NAV = [
  { label: 'Dashboard', to: '/admin/dashboard', icon: LayoutGrid, perm: 'dashboard.view' },
  { label: 'Hotels', to: '/admin/hotels', icon: Building2, perm: 'hotels.view' },
  { label: 'Rooms', to: '/admin/rooms', icon: BedDouble, perm: 'rooms.view' },
];

const CHANNEL_MANAGER_NAV = [
  { label: 'Live Bookings', to: '/admin/bookings', icon: Layers, perm: 'bookings.view' },
  { label: 'Logs', to: '/admin/logs', icon: History, perm: 'logs.view' },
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
  '/admin/sub-users': () => {
    import('../../pages/PlatformSubUsersPage');
  },
  '/admin/settings': () => {
    import('../../pages/SettingsPage');
  },
};

function prefetchAdminRoute(path) {
  ADMIN_PREFETCH_ROUTES[path]?.();
}

const Sidebar = memo(function Sidebar({ isOpen, onClose, onPayNowClick }) {
  const { user } = useAuth();
  const [channelOpen, setChannelOpen] = useState(true);
  const [masterOpen, setMasterOpen] = useState(false);

  const isRestrictedAdmin = user?.role === 'ADMIN';
  const grantedPerms = Array.isArray(user?.permissions) ? user.permissions : [];
  const hasPerm = (code) => !isRestrictedAdmin || grantedPerms.includes(code);
  const visiblePrimaryNav = PRIMARY_NAV.filter((item) => hasPerm(item.perm));
  const visibleChannelNav = CHANNEL_MANAGER_NAV.filter((item) => hasPerm(item.perm));

  const handleNavClick = () => {
    if (typeof window !== 'undefined' && window.innerWidth < 1024) {
      onClose();
    }
  };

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
        className={`fixed inset-y-0 left-0 z-50 w-[250px] bg-[#0F2138] text-white flex flex-col transition-all duration-200 ease-out lg:static shrink-0 overflow-hidden ${
          isOpen ? 'translate-x-0 lg:w-[250px]' : '-translate-x-full lg:translate-x-0 lg:w-0'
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

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto sidebar-scroll px-3 space-y-1">
          {PRIMARY_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.label}
                to={item.to}
                onClick={handleNavClick}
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

          {/* Channel Manager Section */}
          <button
            type="button"
            onClick={() => setChannelOpen((prev) => !prev)}
            className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
          >
            <span className="flex items-center gap-2">
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Channel Manager</span>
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
                    onClick={handleNavClick}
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

          <div className="space-y-1 pt-0.5">
            <NavLink
              to="/admin/sub-users"
              onClick={handleNavClick}
              onMouseEnter={() => prefetchAdminRoute('/admin/sub-users')}
              onFocus={() => prefetchAdminRoute('/admin/sub-users')}
              className={navLinkClass}
            >
              <Users className="w-4 h-4 shrink-0" />
              <span>System User</span>
            </NavLink>
            <NavLink
              to="/admin/settings"
              onClick={handleNavClick}
              onMouseEnter={() => prefetchAdminRoute('/admin/settings')}
              onFocus={() => prefetchAdminRoute('/admin/settings')}
              className={navLinkClass}
            >
              <Settings className="w-4 h-4 shrink-0" />
              <span>Settings</span>
            </NavLink>
            <div className="pt-1">
              <button
                type="button"
                onClick={() => setMasterOpen((prev) => !prev)}
                className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-[13px] font-medium text-slate-300 hover:bg-white/5 hover:text-white transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2.5">
                  <Layers className="w-4 h-4 shrink-0" />
                  <span>Master</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${masterOpen ? 'rotate-0' : '-rotate-90'}`}
                />
              </button>
              {masterOpen && (
                <div className="mt-1 ml-3 pl-3 border-l border-white/10 space-y-1">
                  <NavLink
                    to="/admin/master/rate-plans"
                    onClick={handleNavClick}
                    className={navLinkClass}
                  >
                    <span>Rate Plan Updates</span>
                  </NavLink>
                </div>
              )}
            </div>
          </div>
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
