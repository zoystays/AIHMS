import React, { useState } from "react";
import { ArrowLeft, Lock } from "lucide-react";
import { PhoneInput } from "react-international-phone";
import "react-international-phone/style.css";
import { isValidPhoneNumber } from "libphonenumber-js";

export default function GuestAndPayment({
  guestInfo,
  onChangeGuestInfo,
  paymentMethod,
  onChangePaymentMethod,
  totalAmount,
  onBack,
  onConfirm,
  submitting = false,
}) {
  const [title, setTitle] = useState("Mr");
  const [phoneCountry, setPhoneCountry] = useState("IN");
  const [errors, setErrors] = useState({});

  const fullName = `${guestInfo.firstName || ""}${guestInfo.lastName ? ` ${guestInfo.lastName}` : ""}`.trim();

  const handleNameChange = (value) => {
    const parts = value.trimStart().split(/\s+/);
    const firstName = parts[0] || "";
    const lastName = parts.slice(1).join(" ");
    onChangeGuestInfo({ ...guestInfo, firstName, lastName });
    if (errors.name) {
      setErrors((prev) => ({ ...prev, name: "" }));
    }
  };

  const validate = () => {
    const next = {};
    if (!guestInfo.firstName.trim()) {
      next.name = "Full name is required";
    }
    if (!guestInfo.email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(guestInfo.email.trim())) {
      next.email = "Valid email address is required";
    }
    if (!guestInfo.phone || !isValidPhoneNumber(guestInfo.phone, phoneCountry)) {
      next.phone = "Enter a valid phone number for the selected country";
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!validate() || submitting) return;
    onConfirm();
  };

  const updateField = (field, value) => {
    onChangeGuestInfo({ ...guestInfo, [field]: value });
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: "" }));
    }
  };

  const payMode = paymentMethod === "hotel" ? "hotel" : "now";

  return (
    <form onSubmit={handleSubmit} noValidate>
      <div className="guest-card" style={{ marginBottom: "20px" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "18px",
          }}
        >
          <h2 className="section-title" style={{ margin: 0 }}>
            Traveller Information
          </h2>
          <button type="button" className="btn btn-outline" onClick={onBack}>
            <ArrowLeft size={16} /> Back
          </button>
        </div>

        <div className="form-grid">
          <div className="field-group form-full">
            <label className="field-label" htmlFor="travellerName">
              Title &amp; Name *
            </label>
            <div style={{ display: "flex", gap: "10px" }}>
              <select
                aria-label="Title"
                className="field-input"
                style={{ width: "95px", flexShrink: 0 }}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              >
                <option value="Mr">Mr</option>
                <option value="Mrs">Mrs</option>
                <option value="Ms">Ms</option>
              </select>
              <input
                id="travellerName"
                type="text"
                className="field-input"
                placeholder="Name"
                value={fullName}
                onChange={(e) => handleNameChange(e.target.value)}
              />
            </div>
            {errors.name && <span className="error-text">{errors.name}</span>}
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="phone">
              Phone *
            </label>
            <PhoneInput
              defaultCountry="in"
              value={guestInfo.phone}
              onChange={(phone, meta) => {
                if (meta?.country?.iso2) {
                  setPhoneCountry(meta.country.iso2.toUpperCase());
                }
                updateField("phone", phone);
              }}
              inputProps={{
                id: "phone",
                name: "phone",
                required: true,
              }}
              style={{ width: "100%" }}
              inputStyle={{
                width: "100%",
                height: "42px",
                fontSize: "14px",
                borderRadius: "0 10px 10px 0",
                borderColor: "var(--border)",
              }}
              countrySelectorStyleProps={{
                buttonStyle: {
                  height: "42px",
                  borderRadius: "10px 0 0 10px",
                  borderColor: "var(--border)",
                  padding: "0 10px",
                },
              }}
            />
            {errors.phone && <span className="error-text">{errors.phone}</span>}
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="email">
              Email *
            </label>
            <input
              id="email"
              type="email"
              className="field-input"
              placeholder="Email"
              value={guestInfo.email}
              onChange={(e) => updateField("email", e.target.value)}
            />
            {errors.email && <span className="error-text">{errors.email}</span>}
          </div>

          <div className="field-group form-full">
            <label className="field-label" htmlFor="specialRequests">
              Special Requests
            </label>
            <textarea
              id="specialRequests"
              className="field-textarea"
              placeholder="Special Requests"
              value={guestInfo.specialRequests}
              onChange={(e) => updateField("specialRequests", e.target.value)}
            />
          </div>
        </div>

        <div style={{ display: "flex", gap: "24px", flexWrap: "wrap", marginTop: "18px", marginBottom: "18px" }}>
          <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer", fontWeight: 500 }}>
            <input
              type="radio"
              name="payOption"
              checked={payMode === "now"}
              onChange={() => onChangePaymentMethod("upi")}
            />
            Pay ₹{Number(totalAmount || 0).toLocaleString("en-IN")} Now
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer", fontWeight: 500 }}>
            <input
              type="radio"
              name="payOption"
              checked={payMode === "hotel"}
              onChange={() => onChangePaymentMethod("hotel")}
            />
            Pay ₹{Number(totalAmount || 0).toLocaleString("en-IN")} at Hotel
          </label>
        </div>

        <button
          type="submit"
          className="btn btn-primary btn-block"
          disabled={submitting}
          style={{ padding: "14px 20px", fontSize: "15px" }}
        >
          <Lock size={16} />
          {submitting ? "Confirming Booking..." : "Confirm Booking"}
        </button>
      </div>

      <div className="guest-card">
        <h3 className="section-title" style={{ fontSize: "17px", marginBottom: "10px" }}>
          Reservation &amp; Cancellation Policy :
        </h3>
        <ul style={{ margin: 0, paddingLeft: "18px", color: "#555", fontSize: "14px", lineHeight: 1.7 }}>
          <li>Check-in time is 2:00 PM, Check-out time is 12:00 PM</li>
          <li>Early Checkin and Late Checkout will be charged Extra.</li>
          <li>Cancellation can be done upto 24 hours before checkin using the link on email. No Cancellation or refund will be processed.</li>
        </ul>
      </div>
    </form>
  );
}
