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
  Search,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

const HOTEL_NAV = [
  { label: 'Dashboard', to: '/property/dashboard', icon: LayoutGrid },
  { label: 'Update Rooms', to: '/property/update-rooms', icon: BedDouble },
  { label: 'Update Rates', to: '/property/update-rates', icon: IndianRupee },
  { label: 'My Property', to: '/property/property', icon: Building2 },
  { label: 'Rooms', to: '/property/rooms', icon: BedDouble },
  { label: 'Rates', to: '/property/rates', icon: IndianRupee },
  { label: 'Reservations', to: '/property/reservations', icon: CalendarCheck },
  { label: 'Guests', to: '/property/guests', icon: Users },
  { label: 'Reports', to: '/property/reports', icon: BarChart3 },
  { label: 'Profile / Settings', to: '/property/profile', icon: UserCog },
];

const HOTEL_PREFETCH_ROUTES = {
  '/property/dashboard': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/dashboard');
  },
  '/property/update-rooms': () => {
    import('../../pages/UpdateRoomsPage');
  },
  '/property/update-rates': () => {
    import('../../pages/UpdateRatesPage');
  },
  '/property/property': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/property');
  },
  '/property/rooms': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/rooms');
  },
  '/property/rates': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/rates');
  },
  '/property/reservations': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/bookings');
  },
  '/property/booking-engine': () => {
    import('../../pages/hotel/HotelBookingEnginePage');
    prefetchGet('/hotel-admin/booking-engine/bookings?search=&status_filter=all');
  },
  '/property/manage-rates-inventory': () => {
    import('../../pages/hotel/ManageRatesInventoryPage');
  },
  '/property/guests': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/guests');
  },
  '/property/reports': () => {
    import('../../pages/hotel/HotelPortalPages');
    prefetchGet('/hotel-admin/reports');
  },
  '/property/profile': () => {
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
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  );
  const [exiting, setExiting] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [openDropdown, setOpenDropdown] = useState(null);
  const [openPropertyDetails, setOpenPropertyDetails] = useState(false);

  useEffect(() => {
    const p = location.pathname;
    if (p.startsWith('/property/booking-engine/')) {
      setOpenDropdown('myProperty');
      setOpenPropertyDetails(true);
    } else if (
      p.startsWith('/property/property') ||
      p.startsWith('/property/rooms') ||
      p.startsWith('/property/rates')
    ) {
      setOpenDropdown('myProperty');
    } else if (p.startsWith('/property/pms')) {
      setOpenDropdown('pms');
    } else if (p.startsWith('/property/reports')) {
      setOpenDropdown('reports');
    } else if (p.startsWith('/property/guests') || p.startsWith('/property/staff-management')) {
      setOpenDropdown('userManagement');
    }
  }, [location.pathname]);
  const [ownedProperties, setOwnedProperties] = useState(() => user?.owned_properties || []);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchResults, setSearchResults] = useState({ bookings: [], rooms: [], rates: [] });
  const switcherRef = useRef(null);
  const profileRef = useRef(null);
  const searchRef = useRef(null);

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
    if (!switcherOpen && !profileOpen && !searchOpen) return undefined;
    const handlePointerDown = (e) => {
      if (switcherOpen && switcherRef.current && !switcherRef.current.contains(e.target)) {
        setSwitcherOpen(false);
      }
      if (profileOpen && profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileOpen(false);
      }
      if (searchOpen && searchRef.current && !searchRef.current.contains(e.target)) {
        setSearchOpen(false);
      }
    };
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setSwitcherOpen(false);
        setProfileOpen(false);
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [switcherOpen, profileOpen, searchOpen]);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults({ bookings: [], rooms: [], rates: [] });
      setSearchLoading(false);
      return undefined;
    }

    let cancelled = false;
    setSearchLoading(true);
    const timer = setTimeout(async () => {
      try {
        const [bRes, rRes, rtRes] = await Promise.all([
          hotelOwnerApi.getBookings({ search: q }).catch(() => ({ bookings: [] })),
          hotelOwnerApi.getRooms().catch(() => ({ rooms: [] })),
          hotelOwnerApi.getRates().catch(() => ({ rates: [] })),
        ]);
        if (cancelled) return;
        const ql = q.toLowerCase();
        const bookings = (bRes?.bookings || []).slice(0, 5);
        const rooms = (rRes?.rooms || [])
          .filter(
            (r) =>
              (r.name || '').toLowerCase().includes(ql) ||
              (r.code || '').toLowerCase().includes(ql)
          )
          .slice(0, 5);
        const rates = (rtRes?.rates || [])
          .filter(
            (rp) =>
              (rp.rate_plan_code || rp.code || '').toLowerCase().includes(ql) ||
              (rp.label || '').toLowerCase().includes(ql) ||
              (rp.room_name || '').toLowerCase().includes(ql) ||
              (rp.meal_plan || '').toLowerCase().includes(ql)
          )
          .slice(0, 5);
        setSearchResults({ bookings, rooms, rates });
      } finally {
        if (!cancelled) setSearchLoading(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [searchQuery, selectedPropertyId, hotelAccess?.property_id]);

  const approvedProperties = ownedProperties.filter((p) => p.approval_status === 'approved');
  const unapprovedProperties = ownedProperties.filter((p) => p.approval_status !== 'approved');
  const activeOwnerProperty =
    approvedProperties.find((p) => p.property_id === selectedPropertyId) ||
    approvedProperties[0] ||
    null;

  const handleLogout = async () => {
    await logout();
    navigate(isSuperAdminHotelMode ? '/login' : '/property/login', { replace: true });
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

  const closeSidebarOnMobile = () => {
    if (typeof window !== 'undefined' && window.innerWidth < 1024) {
      setSidebarOpen(false);
    }
  };

  const navClass = ({ isActive }) =>
    `flex items-center gap-3 px-3 py-2.5 text-[13px] font-medium transition-colors ${
      isActive
        ? 'rounded-none bg-[#0E63C6] text-white shadow-sm'
        : 'rounded-lg text-slate-300 hover:text-white hover:bg-white/[0.06]'
    }`;

  return (
    <div className="h-screen overflow-hidden flex bg-[#F7F9FC] text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-[250px] bg-[#0F2138] text-white flex flex-col transition-all duration-200 lg:static shrink-0 overflow-hidden ${
          sidebarOpen ? 'translate-x-0 lg:w-[250px]' : '-translate-x-full lg:translate-x-0 lg:w-0'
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

        <nav className="flex-1 overflow-y-auto sidebar-scroll px-3 space-y-1 py-2">
          {isHotelOwner || isSuperAdminHotelMode ? (
            <>
              <NavLink
                to="/property/dashboard"
                onClick={closeSidebarOnMobile}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/dashboard']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/property/dashboard']?.()}
                className={navClass}
              >
                <LayoutGrid className="w-4 h-4 shrink-0" />
                <span>Dashboard</span>
              </NavLink>
              <NavLink
                to="/property/manage-rates-inventory"
                onClick={closeSidebarOnMobile}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/manage-rates-inventory']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/property/manage-rates-inventory']?.()}
                className={navClass}
              >
                <CalendarRange className="w-4 h-4 shrink-0" />
                <span>Availability Calendar</span>
              </NavLink>
              <NavLink
                to="/property/reservations"
                onClick={closeSidebarOnMobile}
                onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/reservations']?.()}
                onFocus={() => HOTEL_PREFETCH_ROUTES['/property/reservations']?.()}
                className={navClass}
              >
                <CalendarCheck className="w-4 h-4 shrink-0" />
                <span>Reservations</span>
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
                <div className="space-y-1 pt-0.5 pl-4">
                  <NavLink
                    to="/property/update-rooms"
                    onClick={closeSidebarOnMobile}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/update-rooms']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/property/update-rooms']?.()}
                    className={navClass}
                  >
                    <BedDouble className="w-4 h-4 shrink-0" />
                    <span>Update Rooms</span>
                  </NavLink>
                  <NavLink
                    to="/property/update-rates"
                    onClick={closeSidebarOnMobile}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/update-rates']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/property/update-rates']?.()}
                    className={navClass}
                  >
                    <IndianRupee className="w-4 h-4 shrink-0" />
                    <span>Update Rates</span>
                  </NavLink>
                  <NavLink
                    to="/property/ota"
                    onClick={closeSidebarOnMobile}
                    className={navClass}
                  >
                    <Globe className="w-4 h-4 shrink-0" />
                    <span>OTA</span>
                  </NavLink>
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'pos'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'pos' ? null : 'pos'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                  <span>Point of Sale</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'pos' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>

              <button
                type="button"
                aria-expanded={openDropdown === 'pms'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'pms' ? null : 'pms'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <Building2 className="w-3.5 h-3.5" />
                  <span>PMS</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'pms' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'pms' && (
                <div className="mt-1 ml-2 pl-3 border-l border-slate-700/80 space-y-1">
                  {[
                    { to: '/property/pms/make-reservation', label: 'Make A Reservation' },
                    { to: '/property/pms/hold-booking', label: 'Hold Booking' },
                    { to: '/property/pms/booking-report', label: 'Booking Report' },
                    { to: '/property/pms/today-checkin', label: 'Today Check-in (In-Out)' },
                    { to: '/property/pms/credit-report', label: 'Credit Report' },
                  ].map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      className={({ isActive }) =>
                        `flex items-center justify-between px-3 py-1.5 rounded-lg text-[12px] font-medium transition-colors ${
                          isActive
                            ? 'bg-blue-600/20 text-blue-300 border border-blue-500/30'
                            : 'text-slate-300 hover:bg-white/5 hover:text-white'
                        }`
                      }
                    >
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'propertyDetails'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'propertyDetails' ? null : 'propertyDetails'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <Building2 className="w-3.5 h-3.5" />
                  <span>Property Details</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'propertyDetails' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'propertyDetails' && (
                <div className="space-y-1 pt-0.5 pl-4">
                  {[
                    { label: 'Hotel Profile & Branding', to: '/property/booking-engine/profile' },
                    { label: 'Homepage Banner', to: '/property/booking-engine/banner' },
                    { label: 'Photo Gallery', to: '/property/booking-engine/gallery' },
                    { label: 'Rooms Content', to: '/property/booking-engine/rooms' },
                    { label: 'Amenities', to: '/property/booking-engine/amenities' },
                    { label: 'Policies', to: '/property/booking-engine/policies' },
                    { label: 'Contact & Location', to: '/property/booking-engine/contact' },
                    { label: 'Preview & Publish', to: '/property/booking-engine/preview' },
                  ].map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      onClick={closeSidebarOnMobile}
                      className={navClass}
                    >
                      <span className="text-xs">{item.label}</span>
                    </NavLink>
                  ))}
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'reports'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'reports' ? null : 'reports'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <BarChart3 className="w-3.5 h-3.5" />
                  <span>Reports</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'reports' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'reports' && (
                <div className="space-y-1 pt-0.5 pl-4">
                  {[
                    { label: 'Revenue Report', to: '/property/reports/revenue', isNew: true },
                    { label: 'Occupancy Report', to: '/property/reports/occupancy', isNew: true },
                    { label: 'Inventory Logs', to: '/property/reports/inventory-logs' },
                    { label: 'Rate Logs', to: '/property/reports/rate-logs' },
                    { label: 'Booking Analytics', to: '/property/reports/booking-analytics' },
                    { label: 'Administration Report', to: '/property/reports/administration' },
                    { label: 'Payment Report', to: '/property/reports/payment' },
                  ].map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      onClick={closeSidebarOnMobile}
                      className={navClass}
                    >
                      <span className="text-xs flex items-center gap-1.5">
                        <span>{item.label}</span>
                        {item.isNew && (
                          <span className="px-1.5 py-0.2 text-[10px] font-semibold bg-red-500 text-white">
                            New
                          </span>
                        )}
                      </span>
                    </NavLink>
                  ))}
                </div>
              )}

              <button
                type="button"
                aria-expanded={openDropdown === 'userManagement'}
                onClick={() =>
                  setOpenDropdown((prev) => (prev === 'userManagement' ? null : 'userManagement'))
                }
                className="w-full flex items-center justify-between px-3 py-2 text-[12px] font-medium text-[#60A5FA] hover:text-blue-300 transition-colors cursor-pointer"
              >
                <span className="flex items-center gap-2">
                  <Users className="w-3.5 h-3.5" />
                  <span>User Management</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform ${
                    openDropdown === 'userManagement' ? 'rotate-0' : '-rotate-90'
                  }`}
                />
              </button>
              {openDropdown === 'userManagement' && (
                <div className="space-y-1 pt-0.5 pl-4">
                  <NavLink
                    to="/property/guests"
                    onClick={closeSidebarOnMobile}
                    onMouseEnter={() => HOTEL_PREFETCH_ROUTES['/property/guests']?.()}
                    onFocus={() => HOTEL_PREFETCH_ROUTES['/property/guests']?.()}
                    className={navClass}
                  >
                    <Users className="w-4 h-4 shrink-0" />
                    <span>Guest Management</span>
                  </NavLink>
                  <NavLink
                    to="/property/staff-management"
                    onClick={closeSidebarOnMobile}
                    className={navClass}
                  >
                    <UserCog className="w-4 h-4 shrink-0" />
                    <span>In House Users</span>
                  </NavLink>
                </div>
              )}

              <NavLink
                to="/property/rooms-rates"
                onClick={closeSidebarOnMobile}
                className={navClass}
              >
                <BedDouble className="w-4 h-4 shrink-0" />
                <span>Rooms &amp; Rates</span>
              </NavLink>

              <NavLink
                to="/property/payment-request"
                onClick={closeSidebarOnMobile}
                className={navClass}
              >
                <IndianRupee className="w-4 h-4 shrink-0" />
                <span>Payment Gateway</span>
              </NavLink>
            </>
          ) : (
            HOTEL_NAV.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={closeSidebarOnMobile}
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
          <div className="flex items-center gap-3 min-w-0 flex-1 max-w-xl">
            <button
              type="button"
              onClick={() => setSidebarOpen((p) => !p)}
              className="w-9 h-9 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 flex items-center justify-center text-slate-600 cursor-pointer shrink-0"
              aria-label="Toggle menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => navigate('/property/room-chart')}
              title="Room Chart"
              aria-label="Room Chart"
              className={`w-9 h-9 rounded-lg border flex items-center justify-center cursor-pointer shrink-0 transition-colors ${
                location.pathname === '/property/room-chart'
                  ? 'border-blue-500 bg-blue-50 text-blue-600'
                  : 'border-slate-200 bg-white hover:bg-slate-50 text-slate-600'
              }`}
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
            <div ref={searchRef} className="relative flex-1 min-w-0 max-w-xs hidden sm:block">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onFocus={() => setSearchOpen(true)}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSearchOpen(true);
                }}
                placeholder="Search bookings, rooms, or rates..."
                className="w-full pl-9 pr-3 py-1.5 text-[12.5px] bg-[#F8FAFC] border border-slate-200 rounded-lg text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/15 focus:border-[#0E63C6]"
              />
              {searchOpen && searchQuery.trim().length >= 2 && (
                <div className="absolute left-0 right-0 mt-1.5 w-80 bg-white border border-slate-200 rounded-xl shadow-xl z-50 max-h-96 overflow-y-auto divide-y divide-slate-100 text-xs">
                  {searchLoading ? (
                    <div className="px-3.5 py-3 text-slate-500">Searching...</div>
                  ) : searchResults.bookings.length === 0 &&
                    searchResults.rooms.length === 0 &&
                    searchResults.rates.length === 0 ? (
                    <div className="px-3.5 py-3 text-slate-500">No matching bookings, rooms, or rates.</div>
                  ) : (
                    <>
                      {searchResults.bookings.length > 0 && (
                        <div className="py-1.5">
                          <div className="px-3.5 py-1 text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                            Bookings
                          </div>
                          {searchResults.bookings.map((b) => (
                            <button
                              key={b.booking_id}
                              type="button"
                              onClick={() => {
                                setSearchOpen(false);
                                navigate('/property/reservations');
                              }}
                              className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <span className="font-semibold text-slate-900 truncate">
                                {b.booking_id} · {b.customer_name}
                              </span>
                              <span className="text-[11px] text-slate-500 shrink-0">{b.channel}</span>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.rooms.length > 0 && (
                        <div className="py-1.5">
                          <div className="px-3.5 py-1 text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                            Rooms
                          </div>
                          {searchResults.rooms.map((rt) => (
                            <button
                              key={rt.id}
                              type="button"
                              onClick={() => {
                                setSearchOpen(false);
                                navigate('/property/rooms');
                              }}
                              className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <span className="font-semibold text-slate-900 truncate">{rt.name}</span>
                              <span className="text-[11px] text-slate-500 shrink-0">{rt.code}</span>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.rates.length > 0 && (
                        <div className="py-1.5">
                          <div className="px-3.5 py-1 text-[10.5px] font-semibold text-slate-400 uppercase tracking-wider">
                            Rates
                          </div>
                          {searchResults.rates.map((rp) => (
                            <button
                              key={rp.id}
                              type="button"
                              onClick={() => {
                                setSearchOpen(false);
                                navigate('/property/rates');
                              }}
                              className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer"
                            >
                              <span className="font-semibold text-slate-900 truncate">
                                {rp.rate_plan_code || rp.code} · {rp.room_name}
                              </span>
                              <span className="text-[11px] font-semibold text-[#0E63C6] shrink-0">
                                ₹{Number(rp.base_rate || 0).toLocaleString('en-IN')}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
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
                          navigate('/property/onboard');
                        }}
                        className="w-full text-center text-xs font-semibold text-[#0E63C6] hover:underline cursor-pointer"
                      >
                        Add Hotel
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

        <main className="flex-1 min-h-0 p-4 sm:p-6 overflow-y-auto overflow-x-hidden sidebar-scroll">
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
