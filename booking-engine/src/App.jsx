import React, { useState, useMemo, useEffect, useCallback } from "react";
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
  fetchPublicHotels,
  fetchHotelBySlug,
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

export default function App() {
  const [urlSlug] = useState(() => getSlugFromUrl());
  const [hotelNotFound, setHotelNotFound] = useState(false);
  const [currentStep, setCurrentStep] = useState(1);
  const [hotels, setHotels] = useState([]);
  const [selectedHotelId, setSelectedHotelId] = useState(null);
  const [loadingHotels, setLoadingHotels] = useState(true);
  const [loadingRooms, setLoadingRooms] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState("");

  const [availableRooms, setAvailableRooms] = useState([]);
  const [checkIn, setCheckIn] = useState("2026-12-15");
  const [checkOut, setCheckOut] = useState("2026-12-16");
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

  // 1. Load hotel by URL slug (if present) or list active hotels
  useEffect(() => {
    let active = true;
    setLoadingHotels(true);
    setHotelNotFound(false);
    setApiError("");

    if (urlSlug) {
      fetchHotelBySlug(urlSlug)
        .then((hotel) => {
          if (!active) return;
          setHotels([hotel]);
          setSelectedHotelId(hotel.id);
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
    } else {
      fetchPublicHotels()
        .then((data) => {
          if (!active) return;
          setHotels(data);
          if (data.length > 0) {
            setSelectedHotelId(data[0].id);
          }
        })
        .catch((err) => {
          if (!active) return;
          setApiError(err.message || "Unable to load hotels from server.");
        })
        .finally(() => {
          if (active) setLoadingHotels(false);
        });
    }

    return () => {
      active = false;
    };
  }, [urlSlug]);

  // 2. Fetch live availability & rates when hotel or dates change
  const loadAvailability = useCallback(async () => {
    if (!selectedHotelId) return;
    setLoadingRooms(true);
    setApiError("");
    try {
      const data = await searchAvailability({
        propertyId: selectedHotelId,
        checkIn,
        checkOut,
        adults: guests.adults,
        children: guests.children,
      });
      // Map backend AvailableRoomOut to RoomCard shape
      const mapped = data.map((r) => ({
        id: r.room_type_id,
        name: r.name,
        description: `Available for ${r.nights} night(s) at ${HOTEL_INFO.name}.`,
        size: "Standard",
        bedType: "King / Twin",
        maxAdults: guests.adults,
        maxChildren: guests.children,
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
    } catch (err) {
      setApiError(err.message || "Failed to check room availability.");
      setAvailableRooms([]);
    } finally {
      setLoadingRooms(false);
    }
  }, [selectedHotelId, checkIn, checkOut, guests.adults, guests.children]);

  useEffect(() => {
    loadAvailability();
  }, [loadAvailability]);

  const selectedHotel = useMemo(
    () => hotels.find((h) => h.id === selectedHotelId) || null,
    [hotels, selectedHotelId]
  );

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
    const taxes = Math.round(taxable * HOTEL_INFO.taxRate);
    const total = taxable + taxes;
    return { subtotal, discount, taxes, total };
  }, [selectedRooms, selectedAddons, nights, totalGuests, promoCode]);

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
    setSelectedRooms({});
    setSelectedAddons({});
    setPromoCode(null);
    setPromoError("");
    setConfirmedBooking(null);
    setBookingRef("");
    setCurrentStep(1);
    loadAvailability();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <Header currentStep={currentStep} onStepClick={setCurrentStep} hotel={selectedHotel} />

      <main className="container" style={{ flex: 1 }}>
        {apiError && (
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
          <div className="card" style={{ maxWidth: 560, margin: "48px auto", padding: 32, textAlign: "center" }}>
            <h1 style={{ margin: "0 0 8px", fontFamily: "var(--font-display)", fontSize: "2rem" }}>
              Hotel Not Found
            </h1>
            <p style={{ margin: "0 0 20px", color: "var(--text-muted)" }}>
              We could not find an active property matching <strong>/{urlSlug}</strong>.
            </p>
            <button
              type="button"
              className="btn btn-gold"
              onClick={() => {
                window.location.href = "/";
              }}
            >
              Browse Available Hotels
            </button>
          </div>
        ) : currentStep === 4 ? (
          <ConfirmationScreen
            bookingRef={bookingRef}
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
                    <h2 className="section-heading">Available Rooms &amp; Suites</h2>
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
                  </section>
                )}

                {currentStep === 2 && (
                  <AddonsSection
                    selectedAddons={selectedAddons}
                    onToggleAddon={handleToggleAddon}
                    totalGuests={totalGuests}
                    nights={nights}
                  />
                )}

                {currentStep === 3 && (
                  <GuestAndPayment
                    guestInfo={guestInfo}
                    onChangeGuestInfo={setGuestInfo}
                    paymentMethod={paymentMethod}
                    onChangePaymentMethod={setPaymentMethod}
                    totalAmount={pricing.total}
                    onBack={() => setCurrentStep(2)}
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
                  setCurrentStep((s) => Math.min(3, s + 1));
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
            <strong>{selectedHotel?.name || HOTEL_INFO.name}</strong> &middot;{" "}
            {selectedHotel
              ? `${selectedHotel.address_line1}, ${selectedHotel.city}`
              : HOTEL_INFO.address}
          </div>
          <div>
            Reservations: {HOTEL_INFO.phone} &middot; {HOTEL_INFO.email}
          </div>
        </div>
      </footer>
    </div>
  );
}
