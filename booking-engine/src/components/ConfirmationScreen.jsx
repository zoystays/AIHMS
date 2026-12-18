import React, { useState } from "react";
import { CheckCircle2, Printer, CalendarPlus, FileText } from "lucide-react";
import { HOTEL_INFO, PAYMENT_METHODS } from "../data/hotelData";
import BookingVoucher from "./BookingVoucher";

export default function ConfirmationScreen({
  bookingRef,
  hotel,
  confirmedBooking,
  checkIn,
  checkOut,
  nights,
  guests,
  selectedRooms,
  selectedAddons,
  pricing,
  guestInfo,
  paymentMethod,
  onNewBooking,
}) {
  const [showVoucher, setShowVoucher] = useState(false);
  const roomItems = Object.values(selectedRooms);
  const addonItems = Object.values(selectedAddons);
  const paymentLabel =
    PAYMENT_METHODS.find((m) => m.id === paymentMethod)?.name || paymentMethod;

  return (
    <div className="card" style={{ maxWidth: 780, margin: "24px auto 60px", padding: 28 }}>
      <div style={{ textAlign: "center", marginBottom: 24 }}>
        <div
          style={{
            width: 60,
            height: 60,
            borderRadius: "50%",
            background: "var(--success-soft)",
            color: "var(--success)",
            display: "inline-grid",
            placeItems: "center",
            marginBottom: 12,
          }}
        >
          <CheckCircle2 size={34} />
        </div>
        <h1 style={{ margin: "0 0 6px", fontSize: "1.6rem" }}>Booking Confirmed!</h1>
        <p style={{ margin: 0, color: "var(--text-muted)" }}>
          Thank you, <strong>{guestInfo.firstName} {guestInfo.lastName}</strong>. A confirmation
          has been prepared for <strong>{guestInfo.email}</strong>.
        </p>
        <button
          type="button"
          className="badge badge-primary"
          onClick={() => setShowVoucher(true)}
          title="Click to view booking voucher"
          style={{
            marginTop: 12,
            fontSize: "0.9rem",
            padding: "6px 14px",
            cursor: "pointer",
            border: "none",
          }}
        >
          Booking ID: {bookingRef}
        </button>
        <div style={{ marginTop: 10 }}>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => setShowVoucher(true)}
            style={{ fontSize: "0.85rem", padding: "6px 14px" }}
          >
            <FileText size={15} /> View Voucher
          </button>
        </div>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: 12,
          background: "var(--surface-alt)",
          border: "1px solid var(--border)",
          borderRadius: 10,
          padding: 16,
          marginBottom: 20,
          fontSize: "0.88rem",
        }}
      >
        <div>
          <div style={{ color: "var(--text-light)", fontSize: "0.76rem" }}>HOTEL</div>
          <strong>{confirmedBooking?.property_name || hotel?.name || ""}</strong>
        </div>
        <div>
          <div style={{ color: "var(--text-light)", fontSize: "0.76rem" }}>CHECK-IN</div>
          <strong>
            {checkIn} ({HOTEL_INFO.checkInTime})
          </strong>
        </div>
        <div>
          <div style={{ color: "var(--text-light)", fontSize: "0.76rem" }}>CHECK-OUT</div>
          <strong>
            {checkOut} ({HOTEL_INFO.checkOutTime})
          </strong>
        </div>
        <div>
          <div style={{ color: "var(--text-light)", fontSize: "0.76rem" }}>GUESTS &amp; STAY</div>
          <strong>
            {guests.adults} Adults, {guests.children} Children &middot; {nights}{" "}
            {nights === 1 ? "Night" : "Nights"}
          </strong>
        </div>
      </div>

      <h3 style={{ margin: "0 0 10px", fontSize: "1rem" }}>Reservation Summary</h3>
      <div style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
        {roomItems.map(({ room, plan, qty }) => (
          <div key={`${room.id}__${plan.id}`} className="summary-row">
            <span>
              {qty}x {room.name} ({plan.name}) &times; {nights}n
            </span>
            <strong>
              {HOTEL_INFO.currency}
              {(plan.pricePerNight * qty * nights).toLocaleString()}
            </strong>
          </div>
        ))}

        {addonItems.map((addon) => {
          const mult =
            addon.pricingType === "per_guest"
              ? guests.adults + guests.children
              : addon.pricingType === "per_night"
              ? nights
              : 1;
          return (
            <div key={addon.id} className="summary-row">
              <span>{addon.name}</span>
              <strong>
                {HOTEL_INFO.currency}
                {(addon.price * mult).toLocaleString()}
              </strong>
            </div>
          );
        })}

        {pricing.discount > 0 && (
          <div className="summary-row" style={{ color: "var(--success)" }}>
            <span>Promo Discount</span>
            <span>
              -{HOTEL_INFO.currency}
              {pricing.discount.toLocaleString()}
            </span>
          </div>
        )}

        <div className="summary-row">
          <span>
            {pricing.taxMissing ? "Taxes & GST" : `Taxes & GST (${pricing.taxRate}%)`}
          </span>
          <span>
            {pricing.taxMissing ? (
              "Tax configuration missing"
            ) : (
              <>
                {HOTEL_INFO.currency}
                {pricing.taxes.toLocaleString()}
              </>
            )}
          </span>
        </div>

        <hr className="summary-divider" />

        <div className="summary-total">
          <span>Total ({paymentLabel})</span>
          <span>
            {HOTEL_INFO.currency}
            {pricing.total.toLocaleString()}
          </span>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: 12,
          marginTop: 26,
        }}
      >
        <button type="button" className="btn btn-outline" onClick={() => window.print()}>
          <Printer size={16} /> Print Confirmation
        </button>
        <button type="button" className="btn btn-primary" onClick={onNewBooking}>
          <CalendarPlus size={16} /> Book Another Stay
        </button>
      </div>
      <BookingVoucher
        open={showVoucher}
        onClose={() => setShowVoucher(false)}
        bookingRef={bookingRef}
        hotel={hotel}
        confirmedBooking={confirmedBooking}
        guestInfo={guestInfo}
        checkIn={checkIn}
        checkOut={checkOut}
        nights={nights}
        guests={guests}
        selectedRooms={selectedRooms}
        pricing={pricing}
        paymentMethod={paymentMethod}
      />
    </div>
  );
}
