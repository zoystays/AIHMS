import { memo, useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Menu,
  Search,
  ChevronDown,
  Bell,
  Settings,
  LogOut,
  User,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { adminApi } from '../../services/api';

const ACTIVE_PROPERTY = {
  name: 'AIHMS SUPER ADMIN',
};

const Header = memo(function Header({ onToggleSidebar, searchQuery, onSearchChange }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [profileOpen, setProfileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchResults, setSearchResults] = useState({ bookings: [], rooms: [], rates: [] });

  const profileRef = useRef(null);
  const notifRef = useRef(null);
  const searchRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileOpen(false);
      }
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    const q = (searchQuery || '').trim();
    if (q.length < 2) {
      setSearchResults({ bookings: [], rooms: [], rates: [] });
      setSearchLoading(false);
      return undefined;
    }

    let cancelled = false;
    setSearchLoading(true);
    const timer = setTimeout(async () => {
      try {
        const [bRes, rRes] = await Promise.all([
          adminApi.getBookings({ search: q, page: 1, pageSize: 5 }).catch(() => ({ bookings: [] })),
          adminApi.getRoomTypes({ search: q, page: 1, pageSize: 8 }).catch(() => ({ room_types: [] })),
        ]);
        if (cancelled) return;
        const ql = q.toLowerCase();
        const bookings = (bRes?.bookings || []).slice(0, 5);
        const roomTypes = rRes?.room_types || [];
        const rooms = roomTypes.slice(0, 5);
        const rates = [];
        for (const rt of roomTypes) {
          for (const rp of rt.rate_plans || []) {
            const fullCode = (rp.rate_plan_code || rp.code || '').toLowerCase();
            const label = (rp.label || '').toLowerCase();
            const rtName = (rt.name || '').toLowerCase();
            if (fullCode.includes(ql) || label.includes(ql) || rtName.includes(ql)) {
              rates.push({
                id: `${rt.id}-${rp.id}`,
                code: rp.rate_plan_code || rp.code,
                label: rp.label,
                roomName: rt.name,
                baseRate: rp.base_rate,
              });
            }
          }
        }
        setSearchResults({ bookings, rooms, rates: rates.slice(0, 5) });
      } finally {
        if (!cancelled) setSearchLoading(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [searchQuery]);

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-3 shrink-0">
      {/* Left: Hamburger & Search */}
      <div className="flex items-center gap-3 flex-1 min-w-0 max-w-md">
        <button
          type="button"
          onClick={onToggleSidebar}
          className="w-9 h-9 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 flex items-center justify-center text-slate-600 shrink-0 cursor-pointer"
          aria-label="Toggle navigation menu"
        >
          <Menu className="w-4 h-4" />
        </button>

        <div ref={searchRef} className="relative flex-1 min-w-0">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onFocus={() => setSearchOpen(true)}
            onChange={(e) => {
              onSearchChange(e.target.value);
              setSearchOpen(true);
            }}
            placeholder="Search bookings, rooms, or rates..."
            className="w-full pl-9 pr-3 py-2 text-[13px] bg-[#F8FAFC] border border-slate-200 rounded-lg text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/15 focus:border-[#0E63C6] transition-colors"
          />
          {searchOpen && (searchQuery || '').trim().length >= 2 && (
            <div className="absolute left-0 right-0 mt-1.5 bg-white border border-slate-200 rounded-xl shadow-xl z-50 max-h-96 overflow-y-auto divide-y divide-slate-100 text-xs">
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
                            navigate('/admin/bookings');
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
                            navigate('/admin/rooms');
                          }}
                          className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer"
                        >
                          <span className="font-semibold text-slate-900 truncate">{rt.name}</span>
                          <span className="text-[11px] text-slate-500 shrink-0">{rt.property_name}</span>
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
                            navigate('/admin/rooms?tab=rates');
                          }}
                          className="w-full px-3.5 py-2 text-left hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer"
                        >
                          <span className="font-semibold text-slate-900 truncate">
                            {rp.code} · {rp.label}
                          </span>
                          <span className="text-[11px] font-semibold text-[#0E63C6] shrink-0">
                            ₹{Number(rp.baseRate || 0).toLocaleString('en-IN')}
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
      </div>

      {/* Right: Property Pill, Bell, Settings, Profile */}
      <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
        {/* Property Status Pill */}
        <div className="hidden xl:flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-[12px] font-semibold text-slate-700">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          <span>{ACTIVE_PROPERTY.name}</span>
        </div>

        {/* Notifications */}
        <div className="relative" ref={notifRef}>
          <button
            type="button"
            onClick={() => setNotifOpen((prev) => !prev)}
            className="relative w-9 h-9 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 flex items-center justify-center text-slate-600 cursor-pointer"
            aria-label="Notifications"
          >
            <Bell className="w-4 h-4" />
            <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#0E63C6] text-white text-[10px] font-bold flex items-center justify-center">
              3
            </span>
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-72 rounded-xl bg-white border border-slate-200 shadow-lg py-2 z-50">
              <div className="px-3.5 py-2 border-b border-slate-100 flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-900">Notifications</span>
                <span className="text-[11px] text-[#0E63C6] font-medium">3 unread</span>
              </div>
              <div className="divide-y divide-slate-100 text-xs">
                <div className="px-3.5 py-2.5 hover:bg-slate-50">
                  <p className="font-medium text-slate-800">Booking #AIH-4821 synced</p>
                  <p className="text-slate-500 mt-0.5">MakeMyTrip · 2 nights · 08:55 AM</p>
                </div>
                <div className="px-3.5 py-2.5 hover:bg-slate-50">
                  <p className="font-medium text-slate-800">Deluxe Room rates published</p>
                  <p className="text-slate-500 mt-0.5">CP, S ₹1,500 &amp; CP, D ₹2,500 · 10:15 AM</p>
                </div>
                <div className="px-3.5 py-2.5 hover:bg-slate-50">
                  <p className="font-medium text-slate-800">Booking.com mapping verified</p>
                  <p className="text-slate-500 mt-0.5">OTA Channel Manager · Yesterday</p>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Settings Shortcut */}
        <button
          type="button"
          onClick={() => navigate('/admin/settings')}
          className="hidden sm:flex w-9 h-9 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 items-center justify-center text-slate-600 cursor-pointer"
          aria-label="Settings"
        >
          <Settings className="w-4 h-4" />
        </button>

        {/* User Profile */}
        <div className="relative" ref={profileRef}>
          <button
            type="button"
            onClick={() => setProfileOpen((prev) => !prev)}
            className="flex items-center gap-2.5 pl-1.5 pr-2 py-1 rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
          >
            <div className="w-8 h-8 rounded-full bg-[#0F2138] text-white text-xs font-bold flex items-center justify-center shrink-0">
              {user?.full_name?.charAt(0)?.toUpperCase() || 'S'}
            </div>
            <div className="hidden md:block text-left leading-tight">
              <div className="text-[12.5px] font-semibold text-slate-900">
                {user?.full_name || 'Super Admin'}
              </div>
              <div className="text-[11px] text-slate-500">
                {user?.role === 'SUPER_ADMIN' || user?.role === 'super_admin'
                  ? 'Super Admin'
                  : user?.role || 'Super Admin'}
              </div>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 hidden md:block" />
          </button>

          {profileOpen && (
            <div className="absolute right-0 mt-2 w-52 rounded-xl bg-white border border-slate-200 shadow-lg py-1.5 z-50">
              <div className="px-3.5 py-2 border-b border-slate-100">
                <p className="text-xs font-semibold text-slate-900">
                  {user?.full_name || 'Super Admin'}
                </p>
                <p className="text-[11px] text-slate-500 truncate">{user?.email || ''}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false);
                  navigate('/admin/settings');
                }}
                className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-700 hover:bg-slate-50 cursor-pointer"
              >
                <User className="w-3.5 h-3.5 text-slate-400" />
                <span>Account Settings</span>
              </button>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-red-600 hover:bg-red-50 cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
});

export default Header;
