import React, { useState } from "react";
import { CreditCard, Smartphone, Building2, Lock, ArrowLeft } from "lucide-react";
import { PAYMENT_METHODS, HOTEL_INFO } from "../data/hotelData";

const METHOD_ICONS = {
  card: CreditCard,
  upi: Smartphone,
  hotel: Building2,
};

export default function GuestAndPayment({
  guestInfo,
  onChangeGuestInfo,
  paymentMethod,
  onChangePaymentMethod,
  totalAmount,
  onBack,
  onConfirm,
}) {
  const [errors, setErrors] = useState({});

  const validate = () => {
    const next = {};
    if (!guestInfo.firstName.trim()) next.firstName = "First name is required";
    if (!guestInfo.lastName.trim()) next.lastName = "Last name is required";
    if (!guestInfo.email.trim() || !/^\S+@\S+\.\S+$/.test(guestInfo.email)) {
      next.email = "Valid email address is required";
    }
    if (!guestInfo.phone.trim() || guestInfo.phone.trim().length < 7) {
      next.phone = "Valid phone number is required";
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (validate()) {
      onConfirm();
    }
  };

  const updateField = (field, value) => {
    onChangeGuestInfo({ ...guestInfo, [field]: value });
    if (errors[field]) {
      setErrors({ ...errors, [field]: undefined });
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate>
      <div className="card" style={{ padding: 20, marginBottom: 20 }}>
        <h2 className="section-heading">Guest Information</h2>
        <div className="form-grid">
          <div className="field-group">
            <label className="field-label" htmlFor="firstName">
              First Name *
            </label>
            <input
              id="firstName"
              type="text"
              className="field-input"
              placeholder="e.g. Aarav"
              value={guestInfo.firstName}
              onChange={(e) => updateField("firstName", e.target.value)}
            />
            {errors.firstName && <span className="error-text">{errors.firstName}</span>}
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="lastName">
              Last Name *
            </label>
            <input
              id="lastName"
              type="text"
              className="field-input"
              placeholder="e.g. Sharma"
              value={guestInfo.lastName}
              onChange={(e) => updateField("lastName", e.target.value)}
            />
            {errors.lastName && <span className="error-text">{errors.lastName}</span>}
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="email">
              Email Address *
            </label>
            <input
              id="email"
              type="email"
              className="field-input"
              placeholder="aarav.sharma@example.com"
              value={guestInfo.email}
              onChange={(e) => updateField("email", e.target.value)}
            />
            {errors.email && <span className="error-text">{errors.email}</span>}
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="phone">
              Phone Number *
            </label>
            <input
              id="phone"
              type="tel"
              className="field-input"
              placeholder="+91 98765 43210"
              value={guestInfo.phone}
              onChange={(e) => updateField("phone", e.target.value)}
            />
            {errors.phone && <span className="error-text">{errors.phone}</span>}
          </div>

          <div className="field-group form-full">
            <label className="field-label" htmlFor="specialRequests">
              Special Requests (Optional)
            </label>
            <textarea
              id="specialRequests"
              className="field-input"
              style={{ height: 80, paddingTop: 10, resize: "vertical" }}
              placeholder="Early check-in, high floor, airport pickup details, dietary preferences..."
              value={guestInfo.specialRequests}
              onChange={(e) => updateField("specialRequests", e.target.value)}
            />
          </div>
        </div>
      </div>

      <div className="card" style={{ padding: 20 }}>
        <h2 className="section-heading">Payment Method</h2>
        <div>
          {PAYMENT_METHODS.map((method) => {
            const Icon = METHOD_ICONS[method.id] || CreditCard;
            const isSelected = paymentMethod === method.id;
            return (
              <label
                key={method.id}
                className={`payment-option ${isSelected ? "selected" : ""}`}
              >
                <input
                  type="radio"
                  name="paymentMethod"
                  checked={isSelected}
                  onChange={() => onChangePaymentMethod(method.id)}
                  style={{ marginTop: 4 }}
                />
                <Icon size={20} color="var(--primary)" style={{ marginTop: 2 }} />
                <div>
                  <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>{method.name}</div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    {method.description}
                  </div>
                </div>
              </label>
            );
          })}
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            marginTop: 18,
            paddingTop: 16,
            borderTop: "1px solid var(--border)",
          }}
        >
          <button type="button" className="btn btn-outline" onClick={onBack}>
            <ArrowLeft size={16} /> Back to Add-ons
          </button>

          <button type="submit" className="btn btn-primary" style={{ height: 46, padding: "0 24px" }}>
            <Lock size={16} />
            {paymentMethod === "hotel"
              ? `Confirm Reservation (${HOTEL_INFO.currency}${totalAmount.toLocaleString()})`
              : `Complete Booking (${HOTEL_INFO.currency}${totalAmount.toLocaleString()})`}
          </button>
        </div>
      </div>
    </form>
  );
}
