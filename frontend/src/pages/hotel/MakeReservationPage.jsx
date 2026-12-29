import React, { useMemo, useState } from 'react';
import {
  Calendar,
  BedDouble,
  Sparkles,
  User,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  AlertCircle,
  Loader2,
  ArrowLeft,
  ArrowRight,
} from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

function todayIso() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function addDaysIso(iso, days) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function nightsBetween(checkin, checkout) {
  if (!checkin || !checkout) return 0;
  const a = new Date(`${checkin}T00:00:00`);
  const b = new Date(`${checkout}T00:00:00`);
  const diff = Math.round((b - a) / (1000 * 60 * 60 * 24));
  return diff > 0 ? diff : 0;
}

const STEPS = [
  { id: 1, title: 'Stay Dates', icon: Calendar },
  { id: 2, title: 'Select Rooms', icon: BedDouble },
  { id: 3, title: 'Add-ons', icon: Sparkles },
  { id: 4, title: 'Guest Details', icon: User },
  { id: 5, title: 'Final Step', icon: CheckCircle2 },
];

export default function MakeReservationPage() {
  const [activeStep, setActiveStep] = useState(1);
  const [completedSteps, setCompletedSteps] = useState([]);

  // Step 1: Stay Dates
  const [checkinDate, setCheckinDate] = useState(todayIso());
  const [checkoutDate, setCheckoutDate] = useState(addDaysIso(todayIso(), 1));
  const [searchingRooms, setSearchingRooms] = useState(false);

  // Step 2: Select Rooms
  const [roomsData, setRoomsData] = useState([]);
  const [ratesData, setRatesData] = useState([]);
  const [selectedRoomCode, setSelectedRoomCode] = useState('');
  const [selectedRatePlanCode, setSelectedRatePlanCode] = useState('');
  const [numRooms, setNumRooms] = useState(1);
  const [numAdults, setNumAdults] = useState(2);
  const [numChildren, setNumChildren] = useState(0);

  // Step 3: Add-ons
  const [specialRequests, setSpecialRequests] = useState('');
  const [bookingThrough, setBookingThrough] = useState('walk_in');

  // Step 4: Guest Details
  const [guestName, setGuestName] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [guestEmail, setGuestEmail] = useState('');
  const [addressLine1, setAddressLine1] = useState('');
  const [city, setCity] = useState('');
  const [country, setCountry] = useState('India');

  // Step 5: Payment & Confirmation
  const [paymentMode, setPaymentMode] = useState('Postpaid');
  const [partialPaymentAmount, setPartialPaymentAmount] = useState('0');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [confirmedBooking, setConfirmedBooking] = useState(null);

  const nights = useMemo(
    () => nightsBetween(checkinDate, checkoutDate),
    [checkinDate, checkoutDate]
  );

  const selectedRoom = useMemo(
    () => roomsData.find((r) => (r.code || r.room_type_id) === selectedRoomCode) || null,
    [roomsData, selectedRoomCode]
  );

  const availableRatePlans = useMemo(() => {
    if (!selectedRoom) return [];
    const roomId = selectedRoom.id || selectedRoom.room_type_id;
    return ratesData.filter(
      (rp) =>
        rp.room_type_id === roomId ||
        rp.room_type_code === selectedRoom.code ||
        !rp.room_type_id
    );
  }, [ratesData, selectedRoom]);

  const selectedRatePlan = useMemo(
    () =>
      availableRatePlans.find(
        (rp) => (rp.code || rp.rate_plan_id) === selectedRatePlanCode
      ) ||
      availableRatePlans[0] ||
      null,
    [availableRatePlans, selectedRatePlanCode]
  );

  const perNightRate = useMemo(() => {
    const raw =
      selectedRatePlan?.base_rate ??
      selectedRatePlan?.rate ??
      selectedRoom?.base_rate ??
      selectedRoom?.default_rate ??
      0;
    return Number(raw) || 0;
  }, [selectedRatePlan, selectedRoom]);

  const roomCharges = useMemo(
    () => perNightRate * numRooms * Math.max(nights, 1),
    [perNightRate, numRooms, nights]
  );

  const taxes = 0;
  const addonCharges = 0;
  const totalAmount = roomCharges + taxes + addonCharges;

  const markCompleted = (stepId) => {
    setCompletedSteps((prev) => (prev.includes(stepId) ? prev : [...prev, stepId]));
  };

  const handleSearchAvailability = async (e) => {
    e.preventDefault();
    setError('');
    if (!checkinDate || !checkoutDate || nights <= 0) {
      setError('Check-out date must be after check-in date.');
      return;
    }
    setSearchingRooms(true);
    try {
      const [roomsRes, ratesRes] = await Promise.all([
        hotelOwnerApi.getRooms(),
        hotelOwnerApi.getRates(),
      ]);
      const rooms = roomsRes?.rooms || roomsRes?.room_types || roomsRes || [];
      const rates = ratesRes?.rate_plans || ratesRes?.rates || ratesRes || [];
      setRoomsData(Array.isArray(rooms) ? rooms : []);
      setRatesData(Array.isArray(rates) ? rates : []);
      if (Array.isArray(rooms) && rooms.length > 0 && !selectedRoomCode) {
        const first = rooms[0];
        setSelectedRoomCode(first.code || first.room_type_id || '');
      }
      markCompleted(1);
      setActiveStep(2);
    } catch (err) {
      setError(err?.message || 'Failed to load room availability.');
    } finally {
      setSearchingRooms(false);
    }
  };

  const handleContinueFromRooms = () => {
    setError('');
    if (!selectedRoom) {
      setError('Please select a room type.');
      return;
    }
    if (numRooms < 1) {
      setError('Room quantity must be at least 1.');
      return;
    }
    const maxRooms = Number(selectedRoom.available_rooms ?? selectedRoom.total_rooms ?? 99);
    if (numRooms > maxRooms) {
      setError(`Only ${maxRooms} room(s) available for ${selectedRoom.name}.`);
      return;
    }
    if (!selectedRatePlanCode && selectedRatePlan) {
      setSelectedRatePlanCode(selectedRatePlan.code || selectedRatePlan.rate_plan_id || '');
    }
    markCompleted(2);
    setActiveStep(3);
  };

  const handleContinueFromAddons = () => {
    setError('');
    markCompleted(3);
    setActiveStep(4);
  };

  const handleContinueFromGuest = (e) => {
    e.preventDefault();
    setError('');
    if (!guestName.trim()) {
      setError('Guest name is required.');
      return;
    }
    if (!guestPhone.trim() && !guestEmail.trim()) {
      setError('Please provide a phone number or email address.');
      return;
    }
    markCompleted(4);
    setActiveStep(5);
  };

  const handleConfirmReservation = async () => {
    if (submitting) return;
    setError('');
    if (!selectedRoom) {
      setError('Room selection is missing.');
      return;
    }
    const ratePlanCode =
      selectedRatePlan?.code || selectedRatePlan?.rate_plan_id || selectedRatePlanCode || 'EP';
    setSubmitting(true);
    try {
      const res = await hotelOwnerApi.createLiveBooking({
        room_type_id: selectedRoom.code || selectedRoom.room_type_id,
        rate_plan_id: ratePlanCode,
        checkin_date: checkinDate,
        checkout_date: checkoutDate,
        num_rooms: Number(numRooms),
        pax: Number(numAdults) + Number(numChildren),
        num_adults: Number(numAdults),
        num_children: Number(numChildren),
        channel: 'Direct',
        payment_mode: paymentMode,
        per_day_rate: perNightRate,
        total_rate: totalAmount,
        customer_name: guestName.trim(),
        customer_email: guestEmail.trim(),
        customer_phone: guestPhone.trim(),
        address_line1: addressLine1.trim() || null,
        city: city.trim() || null,
        country: country.trim() || null,
        special_requests: specialRequests.trim() || null,
        partial_payment_amount: Number(partialPaymentAmount) || 0,
      });
      const createdId = res?.booking?.id || res?.id;
      if (createdId && bookingThrough) {
        await hotelOwnerApi.updateBookingThrough(createdId, bookingThrough).catch(() => {});
      }
      markCompleted(5);
      setConfirmedBooking(res?.booking || res);
    } catch (err) {
      setError(err?.message || 'Failed to confirm reservation.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Make A Reservation</h1>
          <p className="text-sm text-slate-500">
            Create a direct property reservation using live room inventory and rates.
          </p>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {confirmedBooking ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-6 space-y-3">
          <div className="flex items-center gap-2 text-emerald-800 font-semibold text-base">
            <CheckCircle2 className="w-5 h-5" />
            <span>Reservation Confirmed</span>
          </div>
          <p className="text-sm text-emerald-700">
            Booking Reference:{' '}
            <span className="font-semibold">
              {confirmedBooking.booking_reference || confirmedBooking.id || 'Created'}
            </span>
          </p>
          <button
            type="button"
            onClick={() => {
              setConfirmedBooking(null);
              setActiveStep(1);
              setCompletedSteps([]);
            }}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 transition-colors cursor-pointer"
          >
            Create Another Reservation
          </button>
        </div>
      ) : (
        <div className="space-y-0">
          {STEPS.map((step, idx) => {
            const Icon = step.icon;
            const isOpen = activeStep === step.id;
            const isDone = completedSteps.includes(step.id);
            const prevDone = idx > 0 && completedSteps.includes(STEPS[idx - 1].id);
            const isLast = idx === STEPS.length - 1;

            return (
              <div key={step.id} className="flex items-stretch gap-3 sm:gap-4">
                <div className="w-8 shrink-0 flex flex-col items-center">
                  <div
                    className={`w-0.5 h-4 ${
                      idx === 0 ? 'bg-transparent' : prevDone ? 'bg-emerald-500' : 'bg-slate-200'
                    }`}
                  />
                  <span
                    className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors ${
                      isDone
                        ? 'bg-emerald-600 text-white'
                        : isOpen
                        ? 'bg-blue-600 text-white ring-4 ring-blue-100'
                        : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    {step.id}
                  </span>
                  {!isLast && (
                    <div
                      className={`w-0.5 flex-1 min-h-4 ${
                        isDone ? 'bg-emerald-500' : 'bg-slate-200'
                      }`}
                    />
                  )}
                </div>

                <div className={`flex-1 min-w-0 ${isLast ? '' : 'pb-4'}`}>
                  <div className="rounded-xl border border-slate-300 bg-white shadow-xs overflow-hidden">
                    <button
                      type="button"
                      onClick={() => {
                        if (isDone || step.id <= activeStep) setActiveStep(step.id);
                      }}
                      className="w-full flex items-center justify-between px-5 py-4 text-left hover:bg-slate-50/70 transition-colors cursor-pointer"
                    >
                      <div className="flex items-center gap-3">
                        <Icon className="w-4 h-4 text-slate-500" />
                        <span className="text-sm font-semibold text-slate-900">{step.title}</span>
                      </div>
                      {isOpen ? (
                        <ChevronUp className="w-4 h-4 text-slate-400" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-slate-400" />
                      )}
                    </button>

                {isOpen && (
                  <div className="border-t border-slate-100 px-5 py-5">
                    {step.id === 1 && (
                      <form onSubmit={handleSearchAvailability} className="space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Check-in Date
                            </label>
                            <input
                              type="date"
                              value={checkinDate}
                              min={todayIso()}
                              onChange={(e) => setCheckinDate(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              required
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Check-out Date
                            </label>
                            <input
                              type="date"
                              value={checkoutDate}
                              min={addDaysIso(checkinDate || todayIso(), 1)}
                              onChange={(e) => setCheckoutDate(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              required
                            />
                          </div>
                          <div className="flex items-end">
                            <button
                              type="submit"
                              disabled={searchingRooms}
                              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60 transition-colors cursor-pointer"
                            >
                              {searchingRooms && <Loader2 className="w-4 h-4 animate-spin" />}
                              <span>Search Availability</span>
                            </button>
                          </div>
                        </div>
                        <p className="text-xs text-slate-500">
                          Stay duration: <span className="font-medium text-slate-700">{nights}</span>{' '}
                          night(s)
                        </p>
                      </form>
                    )}

                    {step.id === 2 && (
                      <div className="space-y-4">
                        {roomsData.length === 0 ? (
                          <p className="text-sm text-slate-500">
                            No active room types found for this property.
                          </p>
                        ) : (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div>
                              <label className="block text-xs font-medium text-slate-600 mb-1">
                                Room Type
                              </label>
                              <select
                                value={selectedRoomCode}
                                onChange={(e) => {
                                  setSelectedRoomCode(e.target.value);
                                  setSelectedRatePlanCode('');
                                }}
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              >
                                {roomsData.map((r) => {
                                  const code = r.code || r.room_type_id;
                                  const avail = r.available_rooms ?? r.total_rooms ?? '-';
                                  return (
                                    <option key={code} value={code}>
                                      {r.name} (Avail: {avail})
                                    </option>
                                  );
                                })}
                              </select>
                            </div>
                            <div>
                              <label className="block text-xs font-medium text-slate-600 mb-1">
                                Rate Plan
                              </label>
                              <select
                                value={selectedRatePlan?.code || selectedRatePlan?.rate_plan_id || ''}
                                onChange={(e) => setSelectedRatePlanCode(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              >
                                {availableRatePlans.length === 0 ? (
                                  <option value="EP">Standard Rate</option>
                                ) : (
                                  availableRatePlans.map((rp) => {
                                    const code = rp.code || rp.rate_plan_id;
                                    return (
                                      <option key={code} value={code}>
                                        {rp.name || code} — ₹{rp.base_rate ?? rp.rate ?? 0}/night
                                      </option>
                                    );
                                  })
                                )}
                              </select>
                            </div>
                            <div>
                              <label className="block text-xs font-medium text-slate-600 mb-1">
                                Room Quantity
                              </label>
                              <input
                                type="number"
                                min={1}
                                max={Number(selectedRoom?.available_rooms ?? selectedRoom?.total_rooms ?? 20)}
                                value={numRooms}
                                onChange={(e) => setNumRooms(Math.max(1, Number(e.target.value) || 1))}
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              />
                            </div>
                            <div className="grid grid-cols-2 gap-3">
                              <div>
                                <label className="block text-xs font-medium text-slate-600 mb-1">
                                  Adults
                                </label>
                                <input
                                  type="number"
                                  min={1}
                                  max={20}
                                  value={numAdults}
                                  onChange={(e) =>
                                    setNumAdults(Math.max(1, Number(e.target.value) || 1))
                                  }
                                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                                />
                              </div>
                              <div>
                                <label className="block text-xs font-medium text-slate-600 mb-1">
                                  Children
                                </label>
                                <input
                                  type="number"
                                  min={0}
                                  max={20}
                                  value={numChildren}
                                  onChange={(e) =>
                                    setNumChildren(Math.max(0, Number(e.target.value) || 0))
                                  }
                                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                                />
                              </div>
                            </div>
                          </div>
                        )}
                        <div className="flex items-center justify-between pt-2">
                          <button
                            type="button"
                            onClick={() => setActiveStep(1)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                          >
                            <ArrowLeft className="w-4 h-4" />
                            <span>Back</span>
                          </button>
                          <button
                            type="button"
                            onClick={handleContinueFromRooms}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 cursor-pointer"
                          >
                            <span>Continue</span>
                            <ArrowRight className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    )}

                    {step.id === 3 && (
                      <div className="space-y-4">
                        <p className="text-sm text-slate-600">
                          No additional paid add-on catalog is configured for this property. You may
                          note any special service requests below.
                        </p>
                        <div>
                          <label className="block text-xs font-medium text-slate-600 mb-1">
                            Special Requests / Notes
                          </label>
                          <textarea
                            rows={3}
                            value={specialRequests}
                            onChange={(e) => setSpecialRequests(e.target.value)}
                            placeholder="Early check-in, airport pickup, extra bed..."
                            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                          />
                        </div>
                        <div className="flex items-center justify-between pt-2">
                          <button
                            type="button"
                            onClick={() => setActiveStep(2)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                          >
                            <ArrowLeft className="w-4 h-4" />
                            <span>Back</span>
                          </button>
                          <button
                            type="button"
                            onClick={handleContinueFromAddons}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 cursor-pointer"
                          >
                            <span>Continue</span>
                            <ArrowRight className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    )}

                    {step.id === 4 && (
                      <form onSubmit={handleContinueFromGuest} className="space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Guest Name *
                            </label>
                            <input
                              type="text"
                              value={guestName}
                              onChange={(e) => setGuestName(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                              required
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Phone Number
                            </label>
                            <input
                              type="tel"
                              value={guestPhone}
                              onChange={(e) => setGuestPhone(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Email Address
                            </label>
                            <input
                              type="email"
                              value={guestEmail}
                              onChange={(e) => setGuestEmail(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Address
                            </label>
                            <input
                              type="text"
                              value={addressLine1}
                              onChange={(e) => setAddressLine1(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              City
                            </label>
                            <input
                              type="text"
                              value={city}
                              onChange={(e) => setCity(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Country
                            </label>
                            <input
                              type="text"
                              value={country}
                              onChange={(e) => setCountry(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                        </div>
                        <div className="flex items-center justify-between pt-2">
                          <button
                            type="button"
                            onClick={() => setActiveStep(3)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                          >
                            <ArrowLeft className="w-4 h-4" />
                            <span>Back</span>
                          </button>
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 cursor-pointer"
                          >
                            <span>Continue</span>
                            <ArrowRight className="w-4 h-4" />
                          </button>
                        </div>
                      </form>
                    )}

                    {step.id === 5 && (
                      <div className="space-y-5">
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2 text-sm">
                          <div className="flex justify-between">
                            <span className="text-slate-600">Stay</span>
                            <span className="font-medium text-slate-900">
                              {checkinDate} → {checkoutDate} ({nights} night{nights === 1 ? '' : 's'})
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-slate-600">Room</span>
                            <span className="font-medium text-slate-900">
                              {selectedRoom?.name || selectedRoomCode} × {numRooms}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-slate-600">Guest</span>
                            <span className="font-medium text-slate-900">{guestName}</span>
                          </div>
                          <div className="border-t border-slate-200 pt-2 flex justify-between">
                            <span className="text-slate-600">Room Charges</span>
                            <span className="font-medium text-slate-900">₹{roomCharges.toFixed(2)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-slate-600">Taxes</span>
                            <span className="font-medium text-slate-900">₹{taxes.toFixed(2)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-slate-600">Add-on Charges</span>
                            <span className="font-medium text-slate-900">₹{addonCharges.toFixed(2)}</span>
                          </div>
                          <div className="border-t border-slate-200 pt-2 flex justify-between text-base font-semibold text-slate-900">
                            <span>Total Amount</span>
                            <span>₹{totalAmount.toFixed(2)}</span>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Payment Mode
                            </label>
                            <select
                              value={paymentMode}
                              onChange={(e) => setPaymentMode(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            >
                              <option value="Postpaid">Postpaid (Pay at Hotel)</option>
                              <option value="Prepaid">Prepaid</option>
                            </select>
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-600 mb-1">
                              Advance / Partial Payment (₹)
                            </label>
                            <input
                              type="number"
                              min={0}
                              step="0.01"
                              value={partialPaymentAmount}
                              onChange={(e) => setPartialPaymentAmount(e.target.value)}
                              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
                            />
                          </div>
                        </div>

                        <div className="flex items-center justify-between pt-2">
                          <button
                            type="button"
                            onClick={() => setActiveStep(4)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                          >
                            <ArrowLeft className="w-4 h-4" />
                            <span>Back</span>
                          </button>
                          <button
                            type="button"
                            disabled={submitting}
                            onClick={handleConfirmReservation}
                            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60 transition-colors cursor-pointer"
                          >
                            {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
                            <span>Confirm Reservation</span>
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
