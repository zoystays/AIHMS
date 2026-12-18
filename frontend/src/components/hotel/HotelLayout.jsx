import { Suspense, useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { hotelOwnerApi, prefetchGet } from '../../services/api';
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
  ChevronDown,
  Check,
  Globe,
  SlidersHorizontal,
  CalendarRange,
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
  '/hotel/booking-engine': () => {
    import('../../pages/hotel/HotelBookingEnginePage');
    prefetchGet('/hotel-admin/booking-engine/bookings?search=&status_filter=all');
  },
  '/hotel/manage-rates-inventory': () => {
    import('../../pages/hotel/ManageRatesInventoryPage');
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
  const {
    user,
    hotelAccess,
    selectedPropertyId,
    selectOwnerProperty,
    isHotelOwner,
    isSuperAdminHotelMode,
    exitHotelAccess,
    logout,
  } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [exiting, setExiting] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [openDropdown, setOpenDropdown] = useState('channel');
  const [ownedProperties, setOwnedProperties] = useState(() => user?.owned_properties || []);
  const switcherRef = useRef(null);
  const profileRef = useRef(null);

  const showOwnerSwitcher = Boolean(isHotelOwner && !isSuperAdminHotelMode);

  useEffect(() => {
    if (!showOwnerSwitcher) return undefined;
    let cancelled = false;
    hotelOwnerApi
      .getOwnedProperties()
      .then((res) => {
        if (cancelled) return;
        const props = res?.properties || [];
        setOwnedProperties(props);
        const currentApproved = props.find(
          (p) => p.property_id === selectedPropertyId && p.approval_status === 'approved'
        );
        if (!currentApproved) {
          const firstApproved = props.find((p) => p.approval_status === 'approved');
          selectOwnerProperty(firstApproved ? firstApproved.property_id : null);
        }
      })
      .catch(() => {
        if (!cancelled && user?.owned_properties) {
          setOwnedProperties(user.owned_properties);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [showOwnerSwitcher, user?.id, user?.owned_properties, selectedPropertyId, selectOwnerProperty]);

  useEffect(() => {
    if (!switcherOpen && !profileOpen) return undefined;
    const handlePointerDown = (e) => {
      if (switcherOpen && switcherRef.current && !switcherRef.current.contains(e.target)) {
        setSwitcherOpen(false);
      }
      if (profileOpen && profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileOpen(false);
      }
    };
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setSwitcherOpen(false);
        setProfileOpen(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [switcherOpen, profileOpen]);

  const approvedProperties = ownedProperties.filter((p) => p.approval_status === 'approved');
  const unapprovedProperties = ownedProperties.filter((p) => p.approval_status !== 'approved');
  const activeOwnerProperty =
    approvedProperties.find((p) => p.property_id === selectedPropertyId) ||
    approvedProperties[0] ||
    null;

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
          {isHotelOwner && !isSuperAdminHotelMode ? (
            <>
              <NavLink
                to="/hotel/dashboard"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/dashboard']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/dashboard']?.()}
                className={navClass}
              >
                <LayoutGrid className="w-4 h-4 shrink-0" />
                <span>Dashboard</span>
              </NavLink>
              <NavLink
                to="/hotel/manage-rates-inventory"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/manage-rates-inventory']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/manage-rates-inventory']?.()}
                className={navClass}
              >
                <CalendarRange className="w-4 h-4 shrink-0" />
                <span>Manage Rates &amp; Inventory</span>
              </NavLink>
              <NavLink
                to="/hotel/reservations"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/reservations']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/reservations']?.()}
                className={navClass}
              >
                <CalendarCheck className="w-4 h-4 shrink-0" />
                <span>Reservations</span>
              </NavLink>
              <NavLink
                to="/hotel/booking-engine"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/booking-engine']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/booking-engine']?.()}
                className={navClass}
              >
                <Globe className="w-4 h-4 shrink-0" />
                <span>Booking Engine</span>
              </NavLink>

              <div className="my-3 border-t border-white/10" role="separator" />

              <button
                type="button"
                aria-expanded={openDropdown === 'channel'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'channel' ? null : 'channel'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                  <span>Channel Manager</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'channel' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'channel' && (
                <div className="space-y-1 pt-0.5">
                  <NavLink
                    to="/hotel/update-rooms"
                    onClick={() => setSidebarOpen(false)}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/update-rooms']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/update-rooms']?.()}
                    className={navClass}
                  >
                    <BedDouble className="w-4 h-4 shrink-0" />
                    <span>Update Rooms</span>
                  </NavLink>
                  <NavLink
                    to="/hotel/update-rates"
                    onClick={() => setSidebarOpen(false)}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/update-rates']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/update-rates']?.()}
                    className={navClass}
                  >
                    <IndianRupee className="w-4 h-4 shrink-0" />
                    <span>Update Rates</span>
                  </NavLink>
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'myProperty'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'myProperty' ? null : 'myProperty'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <Building2 className="w-3.5 h-3.5" />
                  <span>My Property</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'myProperty' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'myProperty' && (
                <div className="space-y-1 pl-4">
                  <NavLink
                    to="/hotel/property"
                    onClick={() => setSidebarOpen(false)}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/property']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/property']?.()}
                    className={navClass}
                  >
                    <Building2 className="w-4 h-4 shrink-0" />
                    <span>Property Details</span>
                  </NavLink>
                  <NavLink
                    to="/hotel/rooms"
                    onClick={() => setSidebarOpen(false)}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/rooms']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/rooms']?.()}
                    className={navClass}
                  >
                    <BedDouble className="w-4 h-4 shrink-0" />
                    <span>Rooms</span>
                  </NavLink>
                  <NavLink
                    to="/hotel/rates"
                    onClick={() => setSidebarOpen(false)}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/rates']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/rates']?.()}
                    className={navClass}
                  >
                    <IndianRupee className="w-4 h-4 shrink-0" />
                    <span>Rates</span>
                  </NavLink>
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'reports'}
                onClick={() => {
                  setOpenDropdown((prev) => (prev === 'reports' ? null : 'reports'));
                  setSidebarOpen(false);
                  navigate('/hotel/reports');
                }}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/reports']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/reports']?.()}
                className="w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-[13px] font-medium text-slate-300 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-3">
                  <BarChart3 className="w-4 h-4 shrink-0" />
                  <span>Reports</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'reports' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              <NavLink
                to="/hotel/hotels"
                onClick={() => setSidebarOpen(false)}
                className={navClass}
              >
                <Building2 className="w-4 h-4 shrink-0" />
                <span>Hotels</span>
              </NavLink>
              <NavLink
                to="/hotel/staff-management"
                onClick={() => setSidebarOpen(false)}
                className={navClass}
              >
                <Users className="w-4 h-4 shrink-0" />
                <span>Staff Management</span>
              </NavLink>
              <NavLink
                to="/hotel/guests"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/guests']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/guests']?.()}
                className={navClass}
              >
                <Users className="w-4 h-4 shrink-0" />
                <span>Guests</span>
              </NavLink>
              <NavLink
                to="/hotel/profile"
                onClick={() => setSidebarOpen(false)}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/hotel/profile']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/hotel/profile']?.()}
                className={navClass}
              >
                <UserCog className="w-4 h-4 shrink-0" />
                <span>Profile / Settings</span>
              </NavLink>
            </>
          ) : (
            HOTEL_NAV.map((item) => {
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
            })
          )}
        </nav>

        {isSuperAdminHotelMode && (
          <div className="p-3.5 border-t border-white/10">
            <button
              type="button"
              disabled={exiting}
              onClick={handleBackToSuperAdmin}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-[13px] font-semibold transition-colors cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>{exiting ? 'Returning...' : 'Back to Super Admin'}</span>
            </button>
          </div>
        )}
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
                : showOwnerSwitcher
                ? activeOwnerProperty
                  ? `${activeOwnerProperty.property_name} (Property #${activeOwnerProperty.property_id})`
                  : 'No Approved Property Selected'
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
            {showOwnerSwitcher && (
              <div ref={switcherRef} className="relative">
                <button
                  type="button"
                  aria-expanded={switcherOpen}
                  aria-haspopup="listbox"
                  onClick={() => setSwitcherOpen((prev) => !prev)}
                  className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#F8FAFC] hover:bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-800 transition-colors cursor-pointer max-w-[240px]"
                >
                  <Building2 className="w-3.5 h-3.5 text-[#0E63C6] shrink-0" />
                  <span className="truncate">
                    {activeOwnerProperty
                      ? `${activeOwnerProperty.property_name} · #${activeOwnerProperty.property_id}`
                      : 'No Approved Hotel'}
                  </span>
                  <ChevronDown
                    className={`w-3.5 h-3.5 text-slate-400 shrink-0 transition-transform ${
                      switcherOpen ? 'rotate-180' : ''
                    }`}
                  />
                </button>

                {switcherOpen && (
                  <div className="absolute right-0 mt-1.5 w-72 bg-white border border-slate-200 rounded-xl shadow-xl z-50 overflow-hidden">
                    <div className="px-3.5 py-2.5 bg-[#F8FAFC] border-b border-slate-100">
                      <div className="text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                        Current active property
                      </div>
                      <div className="text-xs font-bold text-slate-900 mt-0.5 truncate">
                        {activeOwnerProperty
                          ? `${activeOwnerProperty.property_name} – Property #${activeOwnerProperty.property_id}`
                          : 'No approved property available'}
                      </div>
                    </div>

                    <div className="max-h-64 overflow-y-auto divide-y divide-slate-100">
                      {approvedProperties.length > 0 && (
                        <div className="py-1.5">
                          <div className="px-3.5 py-1 text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                            Available approved properties
                          </div>
                          {approvedProperties.map((prop) => {
                            const isCurrent = prop.property_id === activeOwnerProperty?.property_id;
                            return (
                              <button
                                key={prop.property_id}
                                type="button"
                                onClick={() => {
                                  selectOwnerProperty(prop.property_id);
                                  setSwitcherOpen(false);
                                }}
                                className={`w-full px-3.5 py-2 text-left flex items-center justify-between gap-2 text-xs transition-colors cursor-pointer ${
                                  isCurrent
                                    ? 'bg-[#F0F7FF] text-[#0E63C6] font-semibold'
                                    : 'text-slate-700 hover:bg-slate-50'
                                }`}
                              >
                                <span className="truncate">
                                  {prop.property_name} – #{prop.property_id}
                                </span>
                                {isCurrent && <Check className="w-3.5 h-3.5 text-[#0E63C6] shrink-0" />}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {unapprovedProperties.length > 0 && (
                        <div className="py-1.5 bg-slate-50/60">
                          <div className="px-3.5 py-1 text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                            Awaiting approval / unavailable
                          </div>
                          {unapprovedProperties.map((prop) => (
                            <div
                              key={prop.property_id}
                              aria-disabled="true"
                              className="px-3.5 py-2 flex items-center justify-between gap-2 text-xs text-slate-400 cursor-not-allowed"
                            >
                              <span className="truncate">
                                {prop.property_name} – #{prop.property_id}
                              </span>
                              <span
                                className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                                  prop.approval_status === 'rejected'
                                    ? 'bg-red-50 text-red-600'
                                    : 'bg-amber-50 text-amber-700'
                                }`}
                              >
                                {prop.approval_status === 'rejected' ? 'Rejected' : 'Pending'}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="px-3.5 py-2 border-t border-slate-100 bg-[#F8FAFC]">
                      <button
                        type="button"
                        onClick={() => {
                          setSwitcherOpen(false);
                          navigate('/hotel/hotels');
                        }}
                        className="w-full text-center text-xs font-semibold text-[#0E63C6] hover:underline cursor-pointer"
                      >
                        Manage All Hotels
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
            <div ref={profileRef} className="relative">
              <button
                type="button"
                aria-expanded={profileOpen}
                aria-haspopup="menu"
                onClick={() => setProfileOpen((prev) => !prev)}
                className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg hover:bg-slate-100 transition-colors cursor-pointer"
              >
                <div className="w-8 h-8 rounded-full bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center shrink-0">
                  {(user?.full_name || 'O').charAt(0).toUpperCase()}
                </div>
                <div className="hidden sm:block text-left leading-tight">
                  <div className="text-[12.5px] font-semibold text-slate-900">
                    {user?.full_name || 'Hotel Admin'}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {isSuperAdminHotelMode
                      ? 'Super Admin Access Mode'
                      : showOwnerSwitcher
                      ? 'Hotel Owner'
                      : 'Hotel Admin'}
                  </div>
                </div>
                <ChevronDown
                  className={`w-3.5 h-3.5 text-slate-400 transition-transform ${
                    profileOpen ? 'rotate-180' : ''
                  }`}
                />
              </button>

              {profileOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-1.5 w-56 bg-white border border-slate-200 rounded-xl shadow-xl z-50 overflow-hidden"
                >
                  <div className="px-3.5 py-2.5 bg-[#F8FAFC] border-b border-slate-100">
                    <div className="text-xs font-semibold text-slate-900 truncate">
                      {user?.full_name || 'Hotel Admin'}
                    </div>
                    {user?.email && (
                      <div className="text-[11px] text-slate-500 truncate mt-0.5">{user.email}</div>
                    )}
                    <div className="text-[10.5px] font-medium text-[#0E63C6] mt-0.5">
                      {isSuperAdminHotelMode
                        ? 'Super Admin Access Mode'
                        : showOwnerSwitcher
                        ? 'Hotel Owner'
                        : 'Hotel Admin'}
                    </div>
                  </div>
                  <div className="p-1.5">
                    <button
                      type="button"
                      role="menuitem"
                      onClick={async () => {
                        setProfileOpen(false);
                        await handleLogout();
                      }}
                      className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-semibold text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                    >
                      <LogOut className="w-3.5 h-3.5" />
                      <span>Sign Out</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 overflow-x-hidden">
          <Suspense fallback={<PageContentSkeleton />}>
            <Outlet
              key={
                showOwnerSwitcher
                  ? selectedPropertyId || 'none'
                  : isSuperAdminHotelMode
                  ? `sa-${hotelAccess?.property_id || 'none'}`
                  : 'portal'
              }
            />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
