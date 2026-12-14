import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Copy, Check, Eye, EyeOff, Plus, Trash2 } from 'lucide-react';
import { publicOnboardingApi } from '../services/api';
import { useDebouncedValue } from '../hooks/useDebouncedValue';

const HOTEL_CATEGORIES = [
  'Hotel',
  'Resort',
  'Villa',
  'Homestay',
  'Guest House',
  'Apartment',
  'Boutique Hotel',
];

const COUNTRIES = [
  { code: 'IN', label: 'India - (IN)' },
  { code: 'US', label: 'United States - (US)' },
  { code: 'GB', label: 'United Kingdom - (GB)' },
  { code: 'AE', label: 'United Arab Emirates - (AE)' },
  { code: 'SG', label: 'Singapore - (SG)' },
];

const CURRENCIES = [
  { code: 'INR', label: 'INR - Indian Rupee (₹)' },
  { code: 'USD', label: 'USD - US Dollar ($)' },
  { code: 'EUR', label: 'EUR - Euro (€)' },
  { code: 'GBP', label: 'GBP - British Pound (£)' },
  { code: 'AED', label: 'AED - UAE Dirham' },
];

const TIMEZONES = [
  'Asia/Kolkata',
  'UTC',
  'Asia/Dubai',
  'Asia/Singapore',
  'Europe/London',
  'America/New_York',
];

const RATE_TYPES = [
  'Rooms Only (EP)',
  'Bed & Breakfast (CP)',
  'Half Board (MAP)',
  'Full Board (AP)',
];

const createEmptyRoom = () => ({
  name: '',
  num_rooms: '',
  max_guests: '',
  rate_type: 'Rooms Only (EP)',
  rate: '',
  extra_adult_rate: '',
  room_numbers: '',
});

export default function OnboardPropertyPage() {
  const [completed, setCompleted] = useState(null);
  const [copiedFinalUrl, setCopiedFinalUrl] = useState(false);
  const [slugPreview, setSlugPreview] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const [property, setProperty] = useState({
    hotel_name: '',
    category: 'Hotel',
    slug: '',
    country_code: 'IN',
    address: '',
    city: '',
    state: '',
    currency: 'INR',
    timezone: 'Asia/Kolkata',
    mobile: '',
    email: '',
    pin_code: '',
    website: '',
  });

  const debouncedHotelName = useDebouncedValue(property.hotel_name, 300);

  const [rooms, setRooms] = useState([createEmptyRoom()]);
  const [owner, setOwner] = useState({
    full_name: '',
    email: '',
    phone_number: '',
    password: '',
    confirm_password: '',
  });
  const [showOwnerPassword, setShowOwnerPassword] = useState(false);
  const [showOwnerConfirm, setShowOwnerConfirm] = useState(false);

  useEffect(() => {
    const trimmed = debouncedHotelName.trim();
    if (!trimmed) {
      setSlugPreview('');
      return;
    }
    let cancelled = false;
    publicOnboardingApi
      .previewSlug(trimmed)
      .then((res) => {
        if (!cancelled && res?.slug) {
          setSlugPreview(res.slug);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [debouncedHotelName]);

  const updateField = (key, value) => {
    setProperty((prev) => ({ ...prev, [key]: value }));
  };

  const updateRoom = (index, key, value) => {
    setRooms((prev) =>
      prev.map((row, idx) => (idx === index ? { ...row, [key]: value } : row))
    );
  };

  const addRoomRow = () => {
    setRooms((prev) => [...prev, createEmptyRoom()]);
  };

  const removeRoomRow = (index) => {
    setRooms((prev) => (prev.length > 1 ? prev.filter((_, idx) => idx !== index) : prev));
  };

  const validateForm = () => {
    if (!property.hotel_name.trim()) return 'Hotel Name is required.';
    if (!property.category.trim()) return 'Hotel Category is required.';
    if (!property.city.trim()) return 'City is required.';

    if (property.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(property.email.trim())) {
      return 'Please enter a valid email address.';
    }
    if (property.mobile.trim() && !/^[+\d\s()-]{7,20}$/.test(property.mobile.trim())) {
      return 'Please enter a valid mobile number (7–20 digits).';
    }
    if (property.pin_code.trim() && !/^[A-Za-z0-9\s-]{4,12}$/.test(property.pin_code.trim())) {
      return 'Please enter a valid Pin Code.';
    }
    if (property.website.trim()) {
      try {
        new URL(
          property.website.trim().startsWith('http')
            ? property.website.trim()
            : `https://${property.website.trim()}`
        );
      } catch {
        return 'Please enter a valid Website URL.';
      }
    }

    if (rooms.length === 0) return 'At least one room category is required.';
    for (let i = 0; i < rooms.length; i += 1) {
      const r = rooms[i];
      const rowLabel = `Room row ${i + 1}`;
      if (!r.name.trim()) return `${rowLabel}: Room Name is required.`;
      const numRooms = Number(r.num_rooms);
      if (!Number.isInteger(numRooms) || numRooms < 1 || numRooms > 500) {
        return `${rowLabel}: No of Rooms must be a whole number between 1 and 500.`;
      }
      const maxGuests = Number(r.max_guests);
      if (!Number.isInteger(maxGuests) || maxGuests < 1 || maxGuests > 20) {
        return `${rowLabel}: Max Guests must be a whole number between 1 and 20.`;
      }
      const rate = Number(r.rate);
      if (r.rate === '' || Number.isNaN(rate) || rate < 0) {
        return `${rowLabel}: Rate must be 0 or greater.`;
      }
      if (r.extra_adult_rate !== '') {
        const extra = Number(r.extra_adult_rate);
        if (Number.isNaN(extra) || extra < 0) {
          return `${rowLabel}: Extra Adult Rate must be 0 or greater.`;
        }
      }
    }
    if (!owner.full_name.trim()) return 'Owner Full Name is required.';
    if (!owner.email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(owner.email.trim())) {
      return 'A valid Owner Email is required.';
    }
    if (!owner.phone_number.trim() || !/^[+\d\s()-]{7,20}$/.test(owner.phone_number.trim())) {
      return 'A valid Owner Phone Number is required.';
    }
    if (owner.password.length < 8) {
      return 'Owner Password must be at least 8 characters long.';
    }
    if (
      !/[A-Z]/.test(owner.password) ||
      !/[a-z]/.test(owner.password) ||
      !/\d/.test(owner.password) ||
      !/[^A-Za-z0-9]/.test(owner.password)
    ) {
      return 'Owner Password must include uppercase, lowercase, digit, and special character.';
    }
    if (owner.password !== owner.confirm_password) {
      return 'Owner Password and Confirm Password do not match.';
    }

    return '';
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;

    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setSubmitting(true);
    setError('');
    try {
      const payload = {
        hotel_name: property.hotel_name.trim(),
        category: property.category,
        slug: property.slug.trim(),
        country_code: property.country_code,
        address: property.address.trim(),
        city: property.city.trim(),
        state: property.state.trim(),
        currency: property.currency,
        timezone: property.timezone,
        mobile: property.mobile.trim(),
        email: property.email.trim(),
        pin_code: property.pin_code.trim(),
        website: property.website.trim(),
        rooms: rooms.map((r) => ({
          name: r.name.trim(),
          num_rooms: Number(r.num_rooms),
          max_guests: Number(r.max_guests),
          rate_type: r.rate_type,
          rate: Math.round(Number(r.rate)),
          extra_adult_rate:
            r.extra_adult_rate === '' ? 0 : Math.round(Number(r.extra_adult_rate)),
          room_numbers: r.room_numbers.trim(),
        })),
        owner: {
          full_name: owner.full_name.trim(),
          email: owner.email.trim().toLowerCase(),
          phone_number: owner.phone_number.trim(),
          password: owner.password,
          confirm_password: owner.confirm_password,
        },
      };

      const res = await publicOnboardingApi.submit(payload);
      setCompleted(res);
    } catch (err) {
      setError(err?.message || 'Failed to onboard property.');
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls =
    'w-full h-10 px-3 text-[13px] bg-white border border-slate-300 rounded-md text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 focus:border-[#0E63C6] transition-colors';
  const labelCls = 'text-[13px] font-semibold text-slate-700 sm:w-44 shrink-0 pt-2 sm:pt-0';

  if (completed) {
    const finalHotelUrl = `${window.location.origin}/hotel/${completed.slug}`;
    return (
      <div className="min-h-screen bg-[#F7F9FC] flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white rounded-xl border border-slate-200 p-7 text-center space-y-4">
          <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
          <h1 className="text-lg font-bold text-slate-900">Onboarding Completed</h1>
          <p className="text-xs text-slate-600">
            Your property ({completed.category || property.category}) has been onboarded.
            Your permanent hotel URL is:
          </p>
          <div className="flex items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono text-slate-800">
            <span className="truncate">{finalHotelUrl}</span>
            <button
              type="button"
              onClick={() => {
                navigator.clipboard?.writeText(finalHotelUrl).catch(() => {});
                setCopiedFinalUrl(true);
                setTimeout(() => setCopiedFinalUrl(false), 2500);
              }}
              className="inline-flex items-center gap-1 text-[#0E63C6] font-semibold shrink-0 cursor-pointer"
            >
              {copiedFinalUrl ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copiedFinalUrl ? 'Copied' : 'Copy'}</span>
            </button>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
            <Link
              to={`/hotel/${completed.slug}`}
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg border border-slate-200 text-slate-700 text-xs font-semibold"
            >
              Open Hotel Page
            </Link>
            <Link
              to="/hotel/login"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-[#0E63C6] text-white text-xs font-semibold"
            >
              Sign In to Hotel Portal
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F7F9FC] py-8 px-4 sm:px-6">
    <div className="space-y-5 max-w-[1440px] mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-[22px] font-bold text-slate-900 tracking-tight">
            Hotel Onboarding
          </h1>
          <p className="text-[12.5px] text-slate-500 mt-0.5">
            Register your hotel property, rooms, and owner account on AIHMS
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-xs font-medium text-red-700"
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Property Details Card */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 sm:p-6">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-4">
            {/* Left Column */}
            <div className="space-y-4">

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>
                  Hotel Category <span className="text-red-500">*</span> :
                </label>
                <select
                  required
                  value={property.category}
                  onChange={(e) => updateField('category', e.target.value)}
                  className={inputCls}
                >
                  {HOTEL_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Hotel URL Slug :</label>
                <div className="flex-1">
                  <input
                    type="text"
                    value={property.slug}
                    onChange={(e) => updateField('slug', e.target.value)}
                    placeholder={slugPreview || 'Auto-generated from hotel name (e.g. abc-villa)'}
                    className={`${inputCls} font-mono`}
                  />
                  {(property.slug.trim() || slugPreview) && (
                    <div className="text-[11px] text-slate-500 mt-1 font-mono">
                      Public URL: /hotel/{property.slug.trim() || slugPreview}
                    </div>
                  )}
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Country :</label>
                <select
                  value={property.country_code}
                  onChange={(e) => updateField('country_code', e.target.value)}
                  className={inputCls}
                >
                  {COUNTRIES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>
                  City <span className="text-red-500">*</span> :
                </label>
                <input
                  type="text"
                  required
                  value={property.city}
                  onChange={(e) => updateField('city', e.target.value)}
                  className={inputCls}
                />
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Currency :</label>
                <select
                  value={property.currency}
                  onChange={(e) => updateField('currency', e.target.value)}
                  className={inputCls}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Mobile :</label>
                <input
                  type="text"
                  value={property.mobile}
                  onChange={(e) => updateField('mobile', e.target.value)}
                  className={inputCls}
                />
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Pin Code :</label>
                <input
                  type="text"
                  value={property.pin_code}
                  onChange={(e) => updateField('pin_code', e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>

            {/* Right Column */}
            <div className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-start gap-1.5 sm:gap-3">
                <label className={`${labelCls} sm:pt-2.5`}>
                  Name <span className="text-red-500">*</span> :
                </label>
                <div className="w-full">
                  <input
                    type="text"
                    required
                    value={property.hotel_name}
                    onChange={(e) => updateField('hotel_name', e.target.value)}
                    className={inputCls}
                  />
                  <p className="text-[11px] text-slate-500 mt-1">
                    * Display name of the hotel
                  </p>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-start gap-1.5 sm:gap-3">
                <label className={`${labelCls} sm:pt-2`}>Address :</label>
                <textarea
                  rows={2}
                  value={property.address}
                  onChange={(e) => updateField('address', e.target.value)}
                  className="w-full px-3 py-2 text-[13px] bg-white border border-slate-300 rounded-md text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#0E63C6]/20 focus:border-[#0E63C6] transition-colors"
                />
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>State :</label>
                <input
                  type="text"
                  value={property.state}
                  onChange={(e) => updateField('state', e.target.value)}
                  className={inputCls}
                />
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Timezones :</label>
                <select
                  value={property.timezone}
                  onChange={(e) => updateField('timezone', e.target.value)}
                  className={inputCls}
                >
                  {TIMEZONES.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Email :</label>
                <input
                  type="email"
                  value={property.email}
                  onChange={(e) => updateField('email', e.target.value)}
                  className={inputCls}
                />
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Website :</label>
                <input
                  type="url"
                  value={property.website}
                  onChange={(e) => updateField('website', e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Room Details Section */}
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="px-5 py-3.5 bg-[#F4F6F9] border-b border-slate-200">
            <h2 className="text-[14px] font-bold text-slate-800">Room Details</h2>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse min-w-[920px]">
              <thead>
                <tr className="bg-[#EEF1F5] border-b border-slate-200 text-[12px] font-semibold text-slate-700">
                  <th className="py-3 px-3">
                    Name <span className="text-red-500">*</span>
                  </th>
                  <th className="py-3 px-3 w-28">
                    No of Rooms <span className="text-red-500">*</span>
                  </th>
                  <th className="py-3 px-3 w-40">
                    Max Guests (per room) <span className="text-red-500">*</span>
                  </th>
                  <th className="py-3 px-3 w-52">Rate Type (Meal Plan)</th>
                  <th className="py-3 px-3 w-28">
                    Rate <span className="text-red-500">*</span>
                  </th>
                  <th className="py-3 px-3 w-32">Extra Adult Rate</th>
                  <th className="py-3 px-3 w-36">Room Numbers</th>
                  <th className="py-3 px-3 w-24 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {rooms.map((row, idx) => (
                  <tr key={idx} className="bg-white">
                    <td className="p-2.5">
                      <input
                        type="text"
                        required
                        value={row.name}
                        onChange={(e) => updateRoom(idx, 'name', e.target.value)}
                        placeholder="e.g. Deluxe"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <input
                        type="number"
                        required
                        min={1}
                        max={500}
                        value={row.num_rooms}
                        onChange={(e) => updateRoom(idx, 'num_rooms', e.target.value)}
                        placeholder="e.g. 5"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <input
                        type="number"
                        required
                        min={1}
                        max={20}
                        value={row.max_guests}
                        onChange={(e) => updateRoom(idx, 'max_guests', e.target.value)}
                        placeholder="e.g. 2"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <select
                        value={row.rate_type}
                        onChange={(e) => updateRoom(idx, 'rate_type', e.target.value)}
                        className={inputCls}
                      >
                        {RATE_TYPES.map((rt) => (
                          <option key={rt} value={rt}>
                            {rt}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="p-2.5">
                      <input
                        type="number"
                        required
                        min={0}
                        value={row.rate}
                        onChange={(e) => updateRoom(idx, 'rate', e.target.value)}
                        placeholder="e.g. 1500"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <input
                        type="number"
                        min={0}
                        value={row.extra_adult_rate}
                        onChange={(e) => updateRoom(idx, 'extra_adult_rate', e.target.value)}
                        placeholder="e.g. 500"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <input
                        type="text"
                        value={row.room_numbers}
                        onChange={(e) => updateRoom(idx, 'room_numbers', e.target.value)}
                        placeholder="e.g. 101-105"
                        className={inputCls}
                      />
                    </td>
                    <td className="p-2.5">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          onClick={addRoomRow}
                          title="Add room row"
                          aria-label="Add room row"
                          className="w-9 h-9 rounded-md bg-[#00A859] hover:bg-[#008F4C] text-white flex items-center justify-center shadow-2xs transition-colors cursor-pointer"
                        >
                          <Plus className="w-4 h-4 stroke-[2.5]" />
                        </button>
                        {rooms.length > 1 && (
                          <button
                            type="button"
                            onClick={() => removeRoomRow(idx)}
                            title="Remove room row"
                            aria-label="Remove room row"
                            className="w-9 h-9 rounded-md bg-red-50 hover:bg-red-100 text-red-600 border border-red-200 flex items-center justify-center transition-colors cursor-pointer"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Hotel Owner Details Section */}
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="px-5 py-3.5 bg-[#F4F6F9] border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-[14px] font-bold text-slate-800">Hotel Owner Details</h2>
            <span className="text-[11px] font-semibold text-[#1D63C6] bg-[#EBF3FF] px-2.5 py-0.5 rounded">
              Role: hotel_owner
            </span>
          </div>

          <div className="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
              <label className={labelCls}>
                Owner Full Name <span className="text-red-500">*</span> :
              </label>
              <input
                type="text"
                required
                value={owner.full_name}
                onChange={(e) => setOwner((p) => ({ ...p, full_name: e.target.value }))}
                placeholder="e.g. Aravindhan Nair"
                className={inputCls}
              />
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
              <label className={labelCls}>
                Owner Email <span className="text-red-500">*</span> :
              </label>
              <input
                type="email"
                required
                value={owner.email}
                onChange={(e) => setOwner((p) => ({ ...p, email: e.target.value }))}
                placeholder="owner@hotel.com"
                className={inputCls}
              />
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
              <label className={labelCls}>
                Owner Phone Number <span className="text-red-500">*</span> :
              </label>
              <input
                type="text"
                required
                value={owner.phone_number}
                onChange={(e) => setOwner((p) => ({ ...p, phone_number: e.target.value }))}
                placeholder="+91 98765 43210"
                className={inputCls}
              />
            </div>

            <div className="hidden lg:block" />

            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
              <label className={labelCls}>
                Password <span className="text-red-500">*</span> :
              </label>
              <div className="relative w-full">
                <input
                  type={showOwnerPassword ? 'text' : 'password'}
                  required
                  value={owner.password}
                  onChange={(e) => setOwner((p) => ({ ...p, password: e.target.value }))}
                  placeholder="Min 8 chars, upper, lower, digit, symbol"
                  autoComplete="new-password"
                  className={`${inputCls} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowOwnerPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  aria-label="Toggle owner password visibility"
                >
                  {showOwnerPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
              <label className={labelCls}>
                Confirm Password <span className="text-red-500">*</span> :
              </label>
              <div className="relative w-full">
                <input
                  type={showOwnerConfirm ? 'text' : 'password'}
                  required
                  value={owner.confirm_password}
                  onChange={(e) => setOwner((p) => ({ ...p, confirm_password: e.target.value }))}
                  placeholder="Re-enter password"
                  autoComplete="new-password"
                  className={`${inputCls} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowOwnerConfirm((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  aria-label="Toggle confirm password visibility"
                >
                  {showOwnerConfirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Bottom Actions */}
        <div className="flex items-center justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={() => navigate('/admin/hotels')}
            disabled={submitting}
            className="px-5 py-2.5 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-[13px] font-semibold text-slate-700 cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="px-6 py-2.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B53A8] disabled:opacity-60 text-white text-[13px] font-semibold shadow-sm transition-colors cursor-pointer"
          >
            {submitting ? 'Saving Property...' : 'Save Property'}
          </button>
        </div>
      </form>
    </div>
    </div>
  );
}
