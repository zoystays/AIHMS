import React, { useState } from "react";
import { Tag, ArrowRight, Trash2 } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

export default function BookingSummary({
  checkIn,
  checkOut,
  nights,
  guests,
  selectedRooms,
  selectedAddons,
  pricing,
  promoCode,
  promoError,
  onApplyPromo,
  onRemovePromo,
  onRemoveRoom,
  currentStep,
  onProceed,
}) {
  const [promoInput, setPromoInput] = useState("");
  const roomItems = Object.values(selectedRooms);
  const addonItems = Object.values(selectedAddons);
  const hasRooms = roomItems.length > 0;

  return (
    <>
    <aside className="card summary-sidebar">
      <h3 style={{ margin: "0 0 12px", fontSize: "1.1rem", fontWeight: 700 }}>
        Booking Summary
      </h3>

      <div
        style={{
          background: "var(--surface-alt)",
          border: "1px solid var(--border)",
          borderRadius: 8,
          padding: 10,
          fontSize: "0.84rem",
          marginBottom: 12,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
          <span style={{ color: "var(--text-light)" }}>Check-in</span>
          <strong>{checkIn}</strong>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
          <span style={{ color: "var(--text-light)" }}>Check-out</span>
          <strong>{checkOut}</strong>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span style={{ color: "var(--text-light)" }}>Stay &amp; Guests</span>
          <strong>
            {nights} {nights === 1 ? "Night" : "Nights"} &middot; {guests.adults}A,{" "}
            {guests.children}C
          </strong>
        </div>
      </div>

      {!hasRooms ? (
        <p style={{ fontSize: "0.86rem", color: "var(--text-light)", margin: "12px 0" }}>
          Select one or more rooms to view your itemized price breakdown.
        </p>
      ) : (
        <>
          <div style={{ marginBottom: 8 }}>
            <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--text-light)", textTransform: "uppercase" }}>
              Selected Rooms
            </div>
            {roomItems.map(({ room, plan, qty }) => {
              const key = `${room.id}__${plan.id}`;
              const lineTotal = plan.pricePerNight * qty * nights;
              return (
                <div key={key} className="summary-row">
                  <div>
                    <div style={{ fontWeight: 600 }}>
                      {room.name} * {qty}
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <strong>
                      {HOTEL_INFO.currency}
                      {lineTotal.toLocaleString()}
                    </strong>
                    {currentStep === 1 && (
                      <button
                        type="button"
                        onClick={() => onRemoveRoom(key)}
                        title="Remove room"
                        style={{
                          border: "none",
                          background: "transparent",
                          color: "var(--text-light)",
                          cursor: "pointer",
                          padding: 2,
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {addonItems.length > 0 && (
            <div style={{ marginBottom: 8 }}>
              <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--text-light)", textTransform: "uppercase" }}>
                Add-ons
              </div>
              {addonItems.map((addon) => {
                const multiplier =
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
                      {(addon.price * multiplier).toLocaleString()}
                    </strong>
                  </div>
                );
              })}
            </div>
          )}

          <hr className="summary-divider" />

          {/* Promo code */}
          {false && (
            <div style={{ marginBottom: 10 }}>
            {!promoCode ? (
              <div style={{ display: "flex", gap: 6 }}>
                <input
                  type="text"
                  className="field-input"
                  style={{ height: 36, fontSize: "0.84rem" }}
                  placeholder="Promo code (e.g. WELCOME10)"
                  value={promoInput}
                  onChange={(e) => setPromoInput(e.target.value)}
                />
                <button
                  type="button"
                  className="btn btn-outline"
                  style={{ height: 36, padding: "0 12px", fontSize: "0.82rem" }}
                  onClick={() => onApplyPromo(promoInput)}
                >
                  Apply
                </button>
              </div>
            ) : (
              <div
                className="badge badge-success"
                style={{ width: "100%", justifyContent: "space-between", padding: "6px 10px" }}
              >
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Tag size={13} /> {promoCode.code} ({promoCode.label})
                </span>
                <button
                  type="button"
                  onClick={onRemovePromo}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "inherit",
                    cursor: "pointer",
                    fontWeight: 700,
                  }}
                >
                  &times;
                </button>
              </div>
            )}
            {promoError && <div className="error-text" style={{ marginTop: 4 }}>{promoError}</div>}
          </div>
          )}

          <div className="summary-row">
            <span style={{ color: "var(--text-muted)" }}>Subtotal</span>
            <span>
              {HOTEL_INFO.currency}
              {pricing.subtotal.toLocaleString()}
            </span>
          </div>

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
            <span style={{ color: "var(--text-muted)" }}>
              {pricing.taxMissing ? "Taxes & GST" : `Taxes & GST (${pricing.taxRate}%)`}
            </span>
            <span>
              {pricing.taxMissing ? (
                <span style={{ color: "#b91c1c", fontSize: "12px", fontWeight: 500 }}>
                  Tax configuration missing
                </span>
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
            <span>Total Payable</span>
            <span>
              {HOTEL_INFO.currency}
              {pricing.total.toLocaleString()}
            </span>
          </div>
        </>
      )}

      {currentStep < 3 && (
        <button
          type="button"
          className="btn btn-gold"
          style={{ width: "100%", marginTop: 14, height: 46 }}
          disabled={!hasRooms || pricing.taxMissing}
          onClick={onProceed}
        >
          Proceed to Guest Details
          <ArrowRight size={16} />
        </button>
      )}
    </aside>

    {currentStep < 3 && (
      <div className="mobile-summary-bar">
        <div>
          <div style={{ fontSize: "0.75rem", color: "var(--text-light)" }}>
            {hasRooms
              ? `${roomItems.reduce((s, r) => s + r.qty, 0)} Room(s) · ${nights} Night(s)`
              : "No rooms selected"}
          </div>
          <div style={{ fontWeight: 700, fontSize: "1.08rem" }}>
            {HOTEL_INFO.currency}
            {pricing.total.toLocaleString()}
          </div>
        </div>
        <button
          type="button"
          className="btn btn-gold"
          style={{ height: 42, padding: "0 18px" }}
          disabled={!hasRooms || pricing.taxMissing}
          onClick={onProceed}
        >
          Guest Details
          <ArrowRight size={15} />
        </button>
      </div>
    )}
    </>
  );
}
