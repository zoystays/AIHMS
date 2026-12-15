import React, { useState, useMemo } from "react";
import Header from "./components/Header";
import HeroGallery from "./components/HeroGallery";
import SearchBar from "./components/SearchBar";
import RoomCard from "./components/RoomCard";
import AddonsSection from "./components/AddonsSection";
import BookingSummary from "./components/BookingSummary";
import GuestAndPayment from "./components/GuestAndPayment";
import ConfirmationScreen from "./components/ConfirmationScreen";
import { HOTEL_INFO, ROOMS, PROMO_CODES } from "./data/hotelData";

function computeNights(checkIn, checkOut) {
  const start = new Date(checkIn);
  const end = new Date(checkOut);
  const diff = Math.round((end - start) / (1000 * 60 * 60 * 24));
  return diff > 0 ? diff : 1;
}

export default function App() {
  const [currentStep, setCurrentStep] = useState(1);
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
  const [paymentMethod, setPaymentMethod] = useState("card");
  const [bookingRef, setBookingRef] = useState("");

  const nights = useMemo(() => computeNights(checkIn, checkOut), [checkIn, checkOut]);
  const totalGuests = guests.adults + guests.children;

  const handleDatesChange = (nextIn, nextOut) => {
    setCheckIn(nextIn);
    if (new Date(nextOut) <= new Date(nextIn)) {
      const d = new Date(nextIn);
      d.setDate(d.getDate() + 1);
      setCheckOut(d.toISOString().split("T")[0]);
    } else {
      setCheckOut(nextOut);
    }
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

  const handleConfirmBooking = () => {
    const ref = `AG-${Math.random().toString(36).substring(2, 8).toUpperCase()}`;
    setBookingRef(ref);
    setCurrentStep(4);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleNewBooking = () => {
    setSelectedRooms({});
    setSelectedAddons({});
    setPromoCode(null);
    setPromoError("");
    setCurrentStep(1);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <Header currentStep={currentStep} onStepClick={setCurrentStep} />

      <main className="container" style={{ flex: 1 }}>
        {currentStep === 4 ? (
          <ConfirmationScreen
            bookingRef={bookingRef}
            checkIn={checkIn}
            checkOut={checkOut}
            nights={nights}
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
                <HeroGallery />
                <SearchBar
                  checkIn={checkIn}
                  checkOut={checkOut}
                  nights={nights}
                  guests={guests}
                  onChangeDates={handleDatesChange}
                  onChangeGuests={setGuests}
                  onSearch={() => {
                    const el = document.getElementById("rooms-section");
                    el?.scrollIntoView({ behavior: "smooth" });
                  }}
                />
              </>
            )}

            <div className="booking-layout" style={{ marginTop: currentStep > 1 ? 24 : 0 }}>
              <div>
                {currentStep === 1 && (
                  <section id="rooms-section">
                    <h2 className="section-heading">Available Rooms &amp; Suites</h2>
                    {ROOMS.map((room) => (
                      <RoomCard
                        key={room.id}
                        room={room}
                        selectedRooms={selectedRooms}
                        onUpdateRoomQty={handleUpdateRoomQty}
                      />
                    ))}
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
            <strong>{HOTEL_INFO.name}</strong> &middot; {HOTEL_INFO.address}
          </div>
          <div>
            Reservations: {HOTEL_INFO.phone} &middot; {HOTEL_INFO.email}
          </div>
        </div>
      </footer>
    </div>
  );
}
