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
];

const CURRENCIES = [
  { code: 'INR', label: 'INR - Indian Rupee (₹)' },
];

function formatSlugFromName(name) {
  return (name || '')
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48);
}

const RATE_TYPES = [
  { code: 'EP', name: 'European Plan', description: 'Rooms Only' },
  { code: 'CP', name: 'Continental Plan', description: 'Bed & Breakfast' },
  { code: 'MAP', name: 'Modified American Plan', description: 'Breakfast + One Main Meal' },
  { code: 'AP', name: 'American Plan', description: 'Breakfast + Lunch + Dinner' },
  { code: 'AI', name: 'All Inclusive', description: 'All Meals + Included Beverages/Services' },
  { code: 'UAI', name: 'Ultra All Inclusive', description: 'All Meals + Premium Beverages/Additional Services' },
  { code: 'BBP', name: 'Bed & Breakfast Plus', description: 'Breakfast + Selected Additional Benefits' },
  { code: 'DP', name: 'Dinner Plan', description: 'Room + Dinner' },
];

const DEFAULT_TEMP_PASSWORD = 'Admin2123';

const createEmptyRoom = () => ({
  name: '',
  num_rooms: '',
  max_guests: '',
  included_adults: '',
  rate_plans: [
    {
      rate_type_code: 'EP',
      rate: '',
      meal_inclusions: 'Rooms Only',
    },
  ],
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
    password: DEFAULT_TEMP_PASSWORD,
    confirm_password: DEFAULT_TEMP_PASSWORD,
  });
  const [showOwnerPassword, setShowOwnerPassword] = useState(false);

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

  const effectiveSlug = slugPreview || formatSlugFromName(property.hotel_name);

  const updateField = (key, value) => {
    if (key === 'hotel_name') {
      setSlugPreview(formatSlugFromName(value));
    }
    setProperty((prev) => ({ ...prev, [key]: value }));
  };

  const updateRoom = (index, key, value) => {
    setRooms((prev) =>
      prev.map((row, idx) => (idx === index ? { ...row, [key]: value } : row))
    );
  };

  const toggleRoomRateType = (roomIndex, rateTypeItem) => {
    setRooms((prev) =>
      prev.map((row, idx) => {
        if (idx !== roomIndex) return row;
        const exists = (row.rate_plans || []).some(
          (rp) => rp.rate_type_code === rateTypeItem.code
        );
        if (exists) {
          return {
            ...row,
            rate_plans: row.rate_plans.filter(
              (rp) => rp.rate_type_code !== rateTypeItem.code
            ),
          };
        }
        return {
          ...row,
          rate_plans: [
            ...(row.rate_plans || []),
            {
              rate_type_code: rateTypeItem.code,
              rate: '',
              meal_inclusions: rateTypeItem.description,
            },
          ],
        };
      })
    );
  };

  const updateRoomRatePlan = (roomIndex, code, field, value) => {
    setRooms((prev) =>
      prev.map((row, idx) => {
        if (idx !== roomIndex) return row;
        return {
          ...row,
          rate_plans: (row.rate_plans || []).map((rp) =>
            rp.rate_type_code === code ? { ...rp, [field]: value } : rp
          ),
        };
      })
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
      if (r.included_adults !== '') {
        const inc = Number(r.included_adults);
        if (!Number.isInteger(inc) || inc < 1 || inc > maxGuests) {
          return `${rowLabel}: Included Adults must be between 1 and ${maxGuests}.`;
        }
      }
      const selectedPlans = r.rate_plans || [];
      if (selectedPlans.length === 0) {
        return `${rowLabel}: Select at least one Rate Type.`;
      }
      for (const rp of selectedPlans) {
        const rateNum = Number(rp.rate);
        if (rp.rate === '' || Number.isNaN(rateNum) || rateNum < 0) {
          return `${rowLabel} (${rp.rate_type_code}): Rate must be 0 or greater.`;
        }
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
    if (owner.password !== DEFAULT_TEMP_PASSWORD) {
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
        slug: effectiveSlug.trim(),
        country_code: 'IN',
        address: property.address.trim(),
        city: property.city.trim(),
        state: property.state.trim(),
        currency: 'INR',
        timezone: 'Asia/Kolkata',
        mobile: property.mobile.trim(),
        email: property.email.trim(),
        pin_code: property.pin_code.trim(),
        website: property.website.trim(),
        rooms: rooms.map((r) => {
          const maxG = Number(r.max_guests);
          const incAdults =
            r.included_adults === '' ? Math.min(2, maxG) : Number(r.included_adults);
          const plans = (r.rate_plans || []).map((rp) => ({
            rate_type_code: rp.rate_type_code,
            rate: Math.round(Number(rp.rate)),
            meal_inclusions: (rp.meal_inclusions || '').trim(),
          }));
          return {
            name: r.name.trim(),
            num_rooms: Number(r.num_rooms),
            max_guests: maxG,
            included_adults: incAdults,
            rate_type: plans[0]?.rate_type_code || 'EP',
            rate: plans[0]?.rate || 0,
            rate_plans: plans,
            extra_adult_rate:
              r.extra_adult_rate === '' ? 0 : Math.round(Number(r.extra_adult_rate)),
            room_numbers: r.room_numbers.trim(),
          };
        }),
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
                    readOnly
                    value={effectiveSlug}
                    onPaste={(e) => e.preventDefault()}
                    placeholder="Auto-generated from hotel name (e.g. cape-vista-seafront-resort)"
                    className={`${inputCls} font-mono bg-slate-50 text-slate-600 cursor-not-allowed`}
                  />
                  {effectiveSlug && (
                    <div className="text-[11px] text-slate-500 mt-1 font-mono">
                      Public URL: /hotel/{effectiveSlug}
                    </div>
                  )}
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3">
                <label className={labelCls}>Country :</label>
                <select
                  value="IN"
                  disabled
                  aria-readonly="true"
                  className={`${inputCls} bg-slate-50 text-slate-600 cursor-not-allowed`}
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
                  value="INR"
                  disabled
                  aria-readonly="true"
                  className={`${inputCls} bg-slate-50 text-slate-600 cursor-not-allowed`}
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
                <label className={labelCls}>Timezone :</label>
                <input
                  type="text"
                  value="Asia/Kolkata"
                  readOnly
                  disabled
                  aria-label="Timezone"
                  className={`${inputCls} bg-slate-100 text-slate-700 cursor-not-allowed`}
                />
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
          <div className="px-5 py-3.5 bg-[#F4F6F9] border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-[14px] font-bold text-slate-800">Room Details &amp; Rate Plans</h2>
            <button
              type="button"
              onClick={addRoomRow}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#00A859] hover:bg-[#008F4C] text-white text-xs font-semibold cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Room Category</span>
            </button>
          </div>

          <div className="divide-y divide-slate-200">
            {rooms.map((row, idx) => {
              const maxG = Number(row.max_guests) || 0;
              const incAdults =
                row.included_adults === '' ? Math.min(2, maxG || 2) : Number(row.included_adults);
              const extraRate = Number(row.extra_adult_rate) || 0;
              const primaryRate = Number(row.rate_plans?.[0]?.rate);
              const sampleFinal =
                !Number.isNaN(primaryRate) && maxG > incAdults && extraRate > 0
                  ? primaryRate + Math.max(0, maxG - incAdults) * extraRate
                  : null;

              return (
                <div key={idx} className="p-5 space-y-4 bg-white">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-700 uppercase tracking-wide">
                      Room Category #{idx + 1}
                    </span>
                    {rooms.length > 1 && (
                      <button
                        type="button"
                        onClick={() => removeRoomRow(idx)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-red-50 hover:bg-red-100 text-red-600 border border-red-200 text-xs font-medium cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        <span>Remove</span>
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
                    <div className="lg:col-span-2">
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        Room Name <span className="text-red-500">*</span>
                      </label>
                      <input
                        type="text"
                        required
                        value={row.name}
                        onChange={(e) => updateRoom(idx, 'name', e.target.value)}
                        placeholder="e.g. Deluxe"
                        className={inputCls}
                      />
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        No of Rooms <span className="text-red-500">*</span>
                      </label>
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
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        Max Guests <span className="text-red-500">*</span>
                      </label>
                      <input
                        type="number"
                        required
                        min={1}
                        max={20}
                        value={row.max_guests}
                        onChange={(e) => updateRoom(idx, 'max_guests', e.target.value)}
                        placeholder="e.g. 3"
                        className={inputCls}
                      />
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        Included Adults
                      </label>
                      <input
                        type="number"
                        min={1}
                        max={maxG || 20}
                        value={row.included_adults}
                        onChange={(e) => updateRoom(idx, 'included_adults', e.target.value)}
                        placeholder={maxG ? String(Math.min(2, maxG)) : '2'}
                        className={inputCls}
                      />
                    </div>
                    <div>
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        Extra Adult Rate (₹)
                      </label>
                      <input
                        type="number"
                        min={0}
                        value={row.extra_adult_rate}
                        onChange={(e) => updateRoom(idx, 'extra_adult_rate', e.target.value)}
                        placeholder="e.g. 1000"
                        className={inputCls}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 items-center">
                    <div>
                      <label className="block text-[11.5px] font-semibold text-slate-600 mb-1">
                        Room Numbers (optional)
                      </label>
                      <input
                        type="text"
                        value={row.room_numbers}
                        onChange={(e) => updateRoom(idx, 'room_numbers', e.target.value)}
                        placeholder="e.g. 101-105"
                        className={inputCls}
                      />
                    </div>
                    {sampleFinal !== null && (
                      <div className="lg:col-span-2 text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-md px-3 py-2">
                        Capacity preview ({row.rate_plans?.[0]?.rate_type_code}): Base ₹
                        {primaryRate.toLocaleString('en-IN')} ({incAdults} included adults) +{' '}
                        {maxG - incAdults} extra adult(s) × ₹{extraRate.toLocaleString('en-IN')} ={' '}
                        <span className="font-bold text-slate-900">
                          ₹{sampleFinal.toLocaleString('en-IN')}
                        </span>{' '}
                        for {maxG} adults
                      </div>
                    )}
                  </div>

                  {/* Multi-select 8 Rate Types */}
                  <div className="space-y-2">
                    <div className="text-[12px] font-semibold text-slate-700">
                      Select Rate Types <span className="text-red-500">*</span> (at least 1 required)
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {RATE_TYPES.map((rt) => {
                        const selected = (row.rate_plans || []).find(
                          (rp) => rp.rate_type_code === rt.code
                        );
                        return (
                          <div
                            key={rt.code}
                            className={`rounded-lg border p-3 transition-colors ${
                              selected
                                ? 'border-[#0E63C6] bg-[#F4F8FF]'
                                : 'border-slate-200 bg-white'
                            }`}
                          >
                            <label className="flex items-start gap-2.5 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={Boolean(selected)}
                                onChange={() => toggleRoomRateType(idx, rt)}
                                className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#0E63C6]"
                              />
                              <div className="flex-1 min-w-0">
                                <div className="text-xs font-bold text-slate-900">
                                  {rt.code} — {rt.name}
                                </div>
                                <div className="text-[11px] text-slate-500">{rt.description}</div>
                              </div>
                            </label>
                            {selected && (
                              <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-3 gap-2">
                                <div>
                                  <label className="block text-[10.5px] font-semibold text-slate-600 mb-0.5">
                                    Rate (₹) <span className="text-red-500">*</span>
                                  </label>
                                  <input
                                    type="number"
                                    required
                                    min={0}
                                    value={selected.rate}
                                    onChange={(e) =>
                                      updateRoomRatePlan(idx, rt.code, 'rate', e.target.value)
                                    }
                                    placeholder="e.g. 3000"
                                    className="w-full h-8 px-2.5 text-xs bg-white border border-slate-300 rounded"
                                  />
                                </div>
                                <div className="sm:col-span-2">
                                  <label className="block text-[10.5px] font-semibold text-slate-600 mb-0.5">
                                    Hotel Meal Inclusions / Benefits
                                  </label>
                                  <input
                                    type="text"
                                    value={selected.meal_inclusions}
                                    onChange={(e) =>
                                      updateRoomRatePlan(
                                        idx,
                                        rt.code,
                                        'meal_inclusions',
                                        e.target.value
                                      )
                                    }
                                    placeholder={rt.description}
                                    className="w-full h-8 px-2.5 text-xs bg-white border border-slate-300 rounded"
                                  />
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              );
            })}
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

            <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3 lg:col-span-2">
              <label className={labelCls}>
                Temporary Password <span className="text-red-500">*</span> :
              </label>
              <div className="relative w-full">
                <input
                  type={showOwnerPassword ? 'text' : 'password'}
                  required
                  readOnly
                  value={DEFAULT_TEMP_PASSWORD}
                  aria-label="Temporary Password"
                  className={`${inputCls} bg-slate-50 font-mono pr-10 cursor-not-allowed`}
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
