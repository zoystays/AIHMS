import React, { useState, useMemo, useEffect, useCallback } from "react";
import { Building2, Calendar, Users, BedDouble, ArrowRight } from "lucide-react";
import Header from "./components/Header";
import HeroGallery from "./components/HeroGallery";
import SearchBar from "./components/SearchBar";
import RoomCard from "./components/RoomCard";
import AddonsSection from "./components/AddonsSection";
import BookingSummary from "./components/BookingSummary";
import GuestAndPayment from "./components/GuestAndPayment";
import ConfirmationScreen from "./components/ConfirmationScreen";
import { HOTEL_INFO, PROMO_CODES } from "./data/hotelData";
import {
  fetchHotelBySlug,
  fetchPublicHotels,
  searchAvailability,
  createPublicBooking,
  fetchBookingConfirmation,
} from "./api/bookingEngineApi";

function computeNights(checkIn, checkOut) {
  const start = new Date(checkIn);
  const end = new Date(checkOut);
  const diff = Math.round((end - start) / (1000 * 60 * 60 * 24));
  return diff > 0 ? diff : 1;
}

function getSlugFromUrl() {
  const path = window.location.pathname.replace(/^\/+|\/+$/g, "");
  return path || null;
}

function getDefaultCheckIn() {
  const d = new Date();
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getDefaultCheckOut() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export default function App() {
  const [urlSlug, setUrlSlug] = useState(() => getSlugFromUrl());
  const [hotelNotFound, setHotelNotFound] = useState(false);
  const [showHotelDirectory, setShowHotelDirectory] = useState(false);
  const [browseHotels, setBrowseHotels] = useState([]);
  const [loadingBrowseHotels, setLoadingBrowseHotels] = useState(false);
  const [browseHotelsError, setBrowseHotelsError] = useState("");

  useEffect(() => {
    const onPopState = () => setUrlSlug(getSlugFromUrl());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);
  const [currentStep, setCurrentStep] = useState(1);
  const [hotels, setHotels] = useState(() => {
    try {
      const cached = sessionStorage.getItem(`be_hotel_${urlSlug}`);
      return cached ? [JSON.parse(cached)] : [];
    } catch {
      return [];
    }
  });
  const [selectedHotelId, setSelectedHotelId] = useState(() => {
    try {
      const cached = sessionStorage.getItem(`be_hotel_${urlSlug}`);
      return cached ? JSON.parse(cached).id : null;
    } catch {
      return null;
    }
  });
  const [loadingHotels, setLoadingHotels] = useState(true);
  const [loadingRooms, setLoadingRooms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState("");

  const [availableRooms, setAvailableRooms] = useState([]);
  const [checkIn, setCheckIn] = useState(getDefaultCheckIn);
  const [checkOut, setCheckOut] = useState(getDefaultCheckOut);
  const [guests, setGuests] = useState({ adults: 2, children: 0, rooms: 1 });
  const [selectedRooms, setSelectedRooms] = useState({});
  const [selectedAddons, setSelectedAddons] = useState({});
  const [promoCode, setPromoCode] = useState(null);
  const [promoError, setPromoError] = useState("");
  const [guestInfo, setGuestInfo] = useState({
    firstName: "",
    lastName: "",
    email: "",
    phone: "",
    specialRequests: "",
  });
  const [paymentMethod, setPaymentMethod] = useState("hotel");
  const [bookingRef, setBookingRef] = useState("");
  const [confirmedBooking, setConfirmedBooking] = useState(null);

  const nights = useMemo(() => computeNights(checkIn, checkOut), [checkIn, checkOut]);
  const totalGuests = guests.adults + guests.children;

  // 1. Load hotel by URL slug (only when slug is present)
  useEffect(() => {
    if (!urlSlug) {
      setLoadingHotels(false);
      return;
    }

    let active = true;
    setLoadingHotels(true);
    setHotelNotFound(false);
    setApiError("");

    fetchHotelBySlug(urlSlug)
      .then((hotel) => {
        if (!active) return;
        setHotels([hotel]);
        setSelectedHotelId(hotel.id);
        try {
          sessionStorage.setItem(`be_hotel_${urlSlug}`, JSON.stringify(hotel));
        } catch {
          // ignore storage errors
        }
      })
      .catch((err) => {
        if (!active) return;
        if ((err.message || "").toLowerCase().includes("not found")) {
          setHotelNotFound(true);
        } else {
          setApiError(err.message || "Unable to load hotel from server.");
        }
      })
      .finally(() => {
        if (active) setLoadingHotels(false);
      });

    return () => {
      active = false;
    };
  }, [urlSlug]);

  // 2. Fetch live availability & rates when hotel or dates change
  const loadAvailability = useCallback(async () => {
    if (!selectedHotelId) return;
    if (!checkIn || !checkOut) {
      setApiError("Please select both check-in and check-out dates.");
      return;
    }
    const today = getDefaultCheckIn();
    if (checkIn < today) {
      setApiError("Check-in date cannot be in the past.");
      setAvailableRooms([]);
      return;
    }
    if (checkOut <= checkIn) {
      setApiError("Check-out date must be after check-in date.");
      setAvailableRooms([]);
      return;
    }
    if (guests.children > 0) {
      const ages = guests.childAges || [];
      if (ages.length !== guests.children) {
        setApiError("Please select an age for each child.");
        return;
      }
      for (let i = 0; i < guests.children; i++) {
        const age = Number(ages[i]);
        if (ages[i] === undefined || ages[i] === null || ages[i] === "") {
          setApiError(`Please select the age of Child ${i + 1}.`);
          return;
        }
        if (!Number.isInteger(age) || age < 0 || age > 12) {
          setApiError("Please select a valid age between 0 and 12.");
          return;
        }
      }
    }
    setLoadingRooms(true);
    setApiError("");
    try {
      const data = await searchAvailability({
        propertyId: selectedHotelId,
        checkIn,
        checkOut,
        adults: guests.adults,
        children: guests.children,
        numRooms: guests.rooms,
        childAges: guests.childAges || [],
      });
      // Map backend AvailableRoomOut to RoomCard shape
      const mapped = data.map((r) => ({
        id: r.room_type_id,
        name: r.name,
        description: `Available for ${r.nights} night(s) at ${selectedHotel?.name || "this property"}.`,
        size: "Standard",
        bedType: "King / Twin",
        maxAdults: r.max_guests ?? 2,
        maxChildren: 0,
        availableCount: r.available_rooms,
        image:
          "https://images.unsplash.com/photo-1590490360182-c33d57733427?auto=format&fit=crop&w=800&q=80",
        amenities: ["Free Wi-Fi", "Air Conditioning", "24/7 Concierge"],
        ratePlans: r.rate_plans.map((rp) => ({
          id: rp.rate_plan_id,
          name: rp.name,
          perks: [`Meal Plan: ${rp.meal_plan}`],
          pricePerNight: Number(rp.avg_nightly_rate),
          originalPrice: Math.round(Number(rp.avg_nightly_rate) * 1.15),
        })),
      }));
      setAvailableRooms(mapped);
      if (mapped.length > 0 && mapped[0].ratePlans.length > 0) {
        const firstRoom = mapped[0];
        const firstPlan = firstRoom.ratePlans[0];
        const qty = Math.min(guests.rooms || 1, firstRoom.availableCount);
        setSelectedRooms({
          [`${firstRoom.id}__${firstPlan.id}`]: {
            room: firstRoom,
            plan: firstPlan,
            qty,
          },
        });
      } else {
        setSelectedRooms({});
      }
    } catch (err) {
      setApiError(err.message || "Failed to check room availability.");
      setAvailableRooms([]);
    } finally {
      setLoadingRooms(false);
    }
  }, [selectedHotelId, checkIn, checkOut, guests.adults, guests.children, guests.rooms, guests.childAges]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadAvailability();
    }, 250);
    return () => clearTimeout(timer);
  }, [loadAvailability]);

  const selectedHotel = useMemo(
    () => hotels.find((h) => h.id === selectedHotelId) || null,
    [hotels, selectedHotelId]
  );

  useEffect(() => {
    document.title = "Direct Booking Engine";
  }, [selectedHotel]);

  const handleDatesChange = (nextIn, nextOut) => {
    setCheckIn(nextIn);
    if (new Date(nextOut) <= new Date(nextIn)) {
      const d = new Date(nextIn);
      d.setDate(d.getDate() + 1);
      setCheckOut(d.toISOString().split("T")[0]);
    } else {
      setCheckOut(nextOut);
    }
    setSelectedRooms({});
  };

  const handleUpdateRoomQty = (room, plan, delta) => {
    const key = `${room.id}__${plan.id}`;
    setSelectedRooms((prev) => {
      const current = prev[key]?.qty || 0;
      const nextQty = current + delta;
      if (nextQty <= 0) {
        const copy = { ...prev };
        delete copy[key];
        return copy;
      }
      return {
        ...prev,
        [key]: { room, plan, qty: nextQty },
      };
    });
  };

  const handleRemoveRoom = (key) => {
    setSelectedRooms((prev) => {
      const copy = { ...prev };
      delete copy[key];
      return copy;
    });
  };

  const handleToggleAddon = (addon) => {
    setSelectedAddons((prev) => {
      if (prev[addon.id]) {
        const copy = { ...prev };
        delete copy[addon.id];
        return copy;
      }
      return { ...prev, [addon.id]: addon };
    });
  };

  const handleApplyPromo = (rawCode) => {
    const code = rawCode.trim().toUpperCase();
    if (!code) return;
    if (PROMO_CODES[code]) {
      setPromoCode({ code, ...PROMO_CODES[code] });
      setPromoError("");
    } else {
      setPromoError("Invalid promo code. Try WELCOME10 or STAYMORE.");
    }
  };

  const pricing = useMemo(() => {
    const roomsTotal = Object.values(selectedRooms).reduce(
      (sum, { plan, qty }) => sum + plan.pricePerNight * qty * nights,
      0
    );
    const addonsTotal = Object.values(selectedAddons).reduce((sum, addon) => {
      const mult =
        addon.pricingType === "per_guest"
          ? totalGuests
          : addon.pricingType === "per_night"
          ? nights
          : 1;
      return sum + addon.price * mult;
    }, 0);

    const subtotal = roomsTotal + addonsTotal;
    const discount = promoCode ? Math.round((subtotal * promoCode.discountPercent) / 100) : 0;
    const taxable = Math.max(0, subtotal - discount);
    const hasPropTax = selectedHotel?.tax_rate !== null && selectedHotel?.tax_rate !== undefined;
    const propTaxRate = hasPropTax ? Number(selectedHotel.tax_rate) : null;
    const taxes = hasPropTax
      ? Math.round(taxable * (propTaxRate / 100))
      : Math.round(
          Object.values(selectedRooms).reduce((sum, { plan, qty }) => {
            const itemNet = plan.pricePerNight * qty * nights;
            const itemRate = plan.pricePerNight <= 7500 ? 5 : 18;
            return sum + itemNet * (itemRate / 100);
          }, 0) +
            Math.max(0, addonsTotal - discount) * 0.05
        );
    const taxRate =
      hasPropTax
        ? propTaxRate
        : taxable > 0
        ? Number(((taxes / taxable) * 100).toFixed(2))
        : 5;
    const taxMissing = false;
    const total = taxable + taxes;
    return { subtotal, discount, taxes, total, taxRate, taxMissing };
  }, [selectedRooms, selectedAddons, nights, totalGuests, promoCode, selectedHotel]);

  const handleConfirmBooking = async () => {
    const firstSelected = Object.values(selectedRooms)[0];
    if (!firstSelected || !selectedHotelId) return;

    setSubmitting(true);
    setApiError("");
    try {
      const created = await createPublicBooking({
        property_id: selectedHotelId,
        room_type_id: firstSelected.room.id,
        rate_plan_id: firstSelected.plan.id,
        check_in: checkIn,
        check_out: checkOut,
        num_rooms: firstSelected.qty,
        adults: guests.adults,
        children: guests.children,
        customer_name: `${guestInfo.firstName} ${guestInfo.lastName}`.trim(),
        customer_email: guestInfo.email.trim(),
        customer_phone: guestInfo.phone.trim(),
        payment_mode: paymentMethod === "hotel" ? "Postpaid" : "Online",
        special_requests: guestInfo.specialRequests || null,
        addons: Object.values(selectedAddons).map((a) => ({ addon_id: a.id, quantity: 1 })),
      });

      const confirmed = await fetchBookingConfirmation(created.confirmation_token);
      setConfirmedBooking(confirmed);
      setBookingRef(confirmed.confirmation_token);
      setCurrentStep(4);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setApiError(err.message || "Failed to complete booking. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleNewBooking = () => {
    setCheckIn(getDefaultCheckIn());
    setCheckOut(getDefaultCheckOut());
    setGuests({ adults: 2, children: 0, rooms: 1, childAges: [] });
    setGuestInfo({
      firstName: "",
      lastName: "",
      email: "",
      phone: "",
      specialRequests: "",
    });
    setPaymentMethod("hotel");
    setSelectedRooms({});
    setSelectedAddons({});
    setPromoCode(null);
    setPromoError("");
    setApiError("");
    setConfirmedBooking(null);
    setBookingRef("");
    setCurrentStep(1);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  if (!urlSlug || (loadingHotels && !selectedHotel && !hotelNotFound)) {
    return null;
  }

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <Header currentStep={currentStep} onStepClick={setCurrentStep} hotel={selectedHotel} hotelNotFound={hotelNotFound} />

      <main className="container" style={{ flex: 1 }}>
        {apiError && currentStep !== 4 && (
          <div
            role="alert"
            style={{
              marginTop: 16,
              padding: "12px 16px",
              borderRadius: 10,
              background: "#fee2e2",
              color: "#991b1b",
              border: "1px solid #fecaca",
              fontSize: "0.9rem",
              fontWeight: 500,
            }}
          >
            {apiError}
          </div>
        )}

        {hotelNotFound ? (
          <div className="card" style={{ maxWidth: 640, margin: "48px auto", padding: 32, textAlign: "center" }}>
            <h1 style={{ margin: "0 0 8px", fontFamily: "var(--font-display)", fontSize: "2rem" }}>
              Hotel Not Found
            </h1>
            <p style={{ margin: "0 0 20px", color: "var(--text-muted)" }}>
              We could not find an active property matching <strong>/{urlSlug}</strong>.
            </p>
            <button
              type="button"
              className="btn btn-gold"
              disabled={loadingBrowseHotels}
              onClick={async () => {
                setShowHotelDirectory(true);
                setLoadingBrowseHotels(true);
                setBrowseHotelsError("");
                try {
                  const list = await fetchPublicHotels();
                  setBrowseHotels(Array.isArray(list) ? list : []);
                } catch (err) {
                  setBrowseHotelsError(err.message || "Unable to load available hotels.");
                  setBrowseHotels([]);
                } finally {
                  setLoadingBrowseHotels(false);
                }
              }}
            >
              {loadingBrowseHotels ? "Loading Hotels..." : "Browse Available Hotels"}
            </button>

            {showHotelDirectory && (
              <div style={{ marginTop: 24, textAlign: "left" }}>
                {loadingBrowseHotels ? (
                  <p style={{ color: "var(--text-muted)", textAlign: "center" }}>Loading available hotels...</p>
                ) : browseHotelsError ? (
                  <p style={{ color: "#b91c1c", textAlign: "center" }}>{browseHotelsError}</p>
                ) : browseHotels.length === 0 ? (
                  <p style={{ color: "var(--text-muted)", textAlign: "center" }}>No active hotels found.</p>
                ) : (
                  <div style={{ display: "grid", gap: 12 }}>
                    {browseHotels.map((h) => (
                      <a
                        key={h.id}
                        href={`/${h.slug}`}
                        className="card"
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 12,
                          width: "100%",
                          minWidth: 0,
                          boxSizing: "border-box",
                          padding: "14px 16px",
                          textDecoration: "none",
                          color: "inherit",
                        }}
                      >
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div style={{ fontWeight: 600, overflowWrap: "anywhere" }}>{h.name}</div>
                          <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                            {h.city}, {h.state} · {h.category}
                          </div>
                        </div>
                        <span className="btn btn-outline" style={{ flexShrink: 0 }}>View</span>
                      </a>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        ) : currentStep === 4 ? (
          <ConfirmationScreen
            bookingRef={bookingRef}
            hotel={selectedHotel}
            confirmedBooking={confirmedBooking}
            checkIn={confirmedBooking?.check_in || checkIn}
            checkOut={confirmedBooking?.check_out || checkOut}
            nights={confirmedBooking?.nights || nights}
            guests={guests}
            selectedRooms={selectedRooms}
            selectedAddons={selectedAddons}
            pricing={pricing}
            guestInfo={guestInfo}
            paymentMethod={paymentMethod}
            onNewBooking={handleNewBooking}
          />
        ) : (
          <>
            {currentStep === 1 && (
              <>
                {hotels.length > 1 && (
                  <div
                    className="card"
                    style={{
                      marginTop: 18,
                      padding: "12px 16px",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      flexWrap: "wrap",
                      gap: 12,
                    }}
                  >
                    <span style={{ fontWeight: 600, fontSize: "0.9rem" }}>
                      Select Property ({hotels.length} available)
                    </span>
                    <select
                      className="field-input"
                      style={{ maxWidth: 320, height: 38 }}
                      value={selectedHotelId || ""}
                      onChange={(e) => {
                        setSelectedHotelId(Number(e.target.value));
                        setSelectedRooms({});
                      }}
                    >
                      {hotels.map((h) => (
                        <option key={h.id} value={h.id}>
                          {h.name} — {h.city}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <HeroGallery hotel={selectedHotel} />
                {selectedHotel && (
                  <div style={{ fontSize: "0.86rem", color: "var(--text-muted)", marginTop: 6 }}>
                    Showing live availability for <strong>{selectedHotel.name}</strong> (
                    {selectedHotel.city}, {selectedHotel.state})
                  </div>
                )}

                <SearchBar
                  checkIn={checkIn}
                  checkOut={checkOut}
                  nights={nights}
                  guests={guests}
                  onChangeDates={handleDatesChange}
                  onChangeGuests={setGuests}
                  onSearch={loadAvailability}
                />
              </>
            )}

            <div className="booking-layout" style={{ marginTop: currentStep > 1 ? 24 : 0 }}>
              <div>
                {currentStep === 1 && (
                  <section id="rooms-section">
                    <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18 }}>
                      <div
                        style={{
                          width: 44,
                          height: 44,
                          borderRadius: 12,
                          background: "#fdf7ea",
                          border: "1px solid #e8d5a7",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          color: "#b4882b",
                          flexShrink: 0,
                        }}
                      >
                        <Building2 size={22} />
                      </div>
                      <div>
                        <h2 className="section-heading" style={{ margin: 0 }}>
                          Available Rooms &amp; Suites
                        </h2>
                        <div style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 2 }}>
                          Experience comfort and luxury at {selectedHotel?.name || "this property"}
                        </div>
                      </div>
                    </div>
                    {loadingHotels || loadingRooms ? (
                      <div className="card" style={{ padding: 24, textAlign: "center" }}>
                        Loading live room availability...
                      </div>
                    ) : availableRooms.length === 0 ? (
                      <div className="card" style={{ padding: 24, textAlign: "center" }}>
                        No rooms available for the selected dates. Please try different dates.
                      </div>
                    ) : (
                      availableRooms.map((room) => (
                        <RoomCard
                          key={room.id}
                          room={room}
                          selectedRooms={selectedRooms}
                          onUpdateRoomQty={handleUpdateRoomQty}
                        />
                      ))
                    )}

                    {Array.isArray(selectedHotel?.addons) && selectedHotel.addons.length > 0 && (
                      <AddonsSection
                        addons={selectedHotel.addons}
                        selectedAddons={selectedAddons}
                        onToggleAddon={handleToggleAddon}
                        nights={nights}
                        totalGuests={totalGuests}
                      />
                    )}

                    {false && Object.keys(selectedRooms).length > 0 && (
                      <div
                        className="card"
                        style={{
                          marginTop: 18,
                          padding: "16px 20px",
                          border: "1px solid #e8d5a7",
                          background: "#fffdf8",
                          display: "flex",
                          flexWrap: "wrap",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 16,
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <Calendar size={18} color="#b4882b" />
                          <div>
                            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Your Stay</div>
                            <div style={{ fontWeight: 600, fontSize: 14 }}>
                              {checkIn} – {checkOut} ({nights} {nights === 1 ? "Night" : "Nights"})
                            </div>
                          </div>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <Users size={18} color="#b4882b" />
                          <div>
                            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Guests</div>
                            <div style={{ fontWeight: 600, fontSize: 14 }}>
                              {guests.adults} {guests.adults === 1 ? "Adult" : "Adults"}, {guests.children}{" "}
                              {guests.children === 1 ? "Child" : "Children"}
                            </div>
                          </div>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <BedDouble size={18} color="#b4882b" />
                          <div>
                            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Rooms</div>
                            <div style={{ fontWeight: 600, fontSize: 14 }}>
                              {Object.values(selectedRooms).reduce((s, x) => s + x.qty, 0)} Room(s)
                            </div>
                          </div>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 16, marginLeft: "auto" }}>
                          <div>
                            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Total Payable</div>
                            <div style={{ fontWeight: 700, fontSize: 20, color: "#1c1917" }}>
                              ₹{Number(pricing.total || 0).toLocaleString("en-IN")}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="btn btn-gold"
                            onClick={() => setCurrentStep(3)}
                            style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "12px 20px" }}
                          >
                            Continue Booking <ArrowRight size={16} />
                          </button>
                        </div>
                      </div>
                    )}
                  </section>
                )}

                {currentStep === 3 && (
                  <GuestAndPayment
                    guestInfo={guestInfo}
                    onChangeGuestInfo={setGuestInfo}
                    paymentMethod={paymentMethod}
                    onChangePaymentMethod={setPaymentMethod}
                    totalAmount={pricing.total}
                    taxMissing={pricing.taxMissing}
                    onBack={() => setCurrentStep(1)}
                    onConfirm={handleConfirmBooking}
                    submitting={submitting}
                  />
                )}
              </div>

              <BookingSummary
                checkIn={checkIn}
                checkOut={checkOut}
                nights={nights}
                guests={guests}
                selectedRooms={selectedRooms}
                selectedAddons={selectedAddons}
                pricing={pricing}
                promoCode={promoCode}
                promoError={promoError}
                onApplyPromo={handleApplyPromo}
                onRemovePromo={() => {
                  setPromoCode(null);
                  setPromoError("");
                }}
                onRemoveRoom={handleRemoveRoom}
                currentStep={currentStep}
                onProceed={() => {
                  setCurrentStep((s) => (s === 1 ? 3 : Math.min(3, s + 1)));
                  window.scrollTo({ top: 0, behavior: "smooth" });
                }}
              />
            </div>
          </>
        )}
      </main>

      <footer className="site-footer">
        <div
          className="container"
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            gap: 12,
          }}
        >
          <div>
            <strong>{selectedHotel?.name || (hotelNotFound ? "Direct Booking Engine" : "")}</strong> &middot;{" "}
            {selectedHotel
              ? `${selectedHotel.address_line1}, ${selectedHotel.city}`
              : HOTEL_INFO.address}
          </div>
          <div>
            {selectedHotel
              ? `${selectedHotel.city}, ${selectedHotel.state}`
              : `Reservations: ${HOTEL_INFO.phone} · ${HOTEL_INFO.email}`}
          </div>
        </div>
      </footer>
    </div>
  );
}
