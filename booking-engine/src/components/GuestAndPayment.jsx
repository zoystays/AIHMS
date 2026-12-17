import React, { useState, useEffect } from "react";
import { ArrowLeft, Lock, CheckCircle2, Mail } from "lucide-react";
import { PhoneInput } from "react-international-phone";
import "react-international-phone/style.css";
import { isValidPhoneNumber } from "libphonenumber-js";
import { sendBookingOtp, verifyBookingOtp } from "../api/bookingEngineApi";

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
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [emailVerified, setEmailVerified] = useState(false);
  const [otpLoading, setOtpLoading] = useState(false);
  const [otpStatus, setOtpStatus] = useState({ type: "", text: "" });
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);
  const [nameInput, setNameInput] = useState(() =>
    `${guestInfo.firstName || ""}${guestInfo.lastName ? ` ${guestInfo.lastName}` : ""}`
  );

  const handleNameChange = (value) => {
    setNameInput(value);
    const trimmed = value.trimStart();
    const idx = trimmed.indexOf(" ");
    if (idx === -1) {
      onChangeGuestInfo({ ...guestInfo, firstName: trimmed, lastName: "" });
    } else {
      onChangeGuestInfo({
        ...guestInfo,
        firstName: trimmed.slice(0, idx),
        lastName: trimmed.slice(idx + 1).trim(),
      });
    }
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
    } else if (!emailVerified) {
      next.email = "Please verify your email with OTP before confirming";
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
                value={nameInput}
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
            <div style={{ display: "flex", gap: 8 }}>
              <input
                id="email"
                type="email"
                className="field-input"
                placeholder="Email"
                value={guestInfo.email}
                onChange={(e) => {
                  updateField("email", e.target.value);
                  setEmailVerified(false);
                  setOtpSent(false);
                  setOtpCode("");
                  setOtpStatus({ type: "", text: "" });
                }}
              />
              {!emailVerified ? (
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={otpLoading || cooldown > 0}
                  onClick={async () => {
                    const email = guestInfo.email.trim();
                    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
                      setErrors((prev) => ({ ...prev, email: "Enter a valid email first" }));
                      return;
                    }
                    setOtpLoading(true);
                    setOtpStatus({ type: "", text: "" });
                    try {
                      await sendBookingOtp(email);
                      setOtpSent(true);
                      setCooldown(60);
                      setOtpStatus({ type: "success", text: "6-digit OTP sent to your email." });
                    } catch (err) {
                      setOtpStatus({ type: "error", text: err.message || "Failed to send OTP." });
                    } finally {
                      setOtpLoading(false);
                    }
                  }}
                  style={{ whiteSpace: "nowrap", flexShrink: 0 }}
                >
                  <Mail size={14} /> {cooldown > 0 ? `Resend (${cooldown}s)` : otpSent ? "Resend OTP" : "Send OTP"}
                </button>
              ) : (
                <span
                  className="badge badge-success"
                  style={{ display: "inline-flex", alignItems: "center", gap: 4, whiteSpace: "nowrap", padding: "0 10px" }}
                >
                  <CheckCircle2 size={14} /> Verified
                </span>
              )}
            </div>
            {errors.email && <span className="error-text">{errors.email}</span>}
            {otpSent && !emailVerified && (
              <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  className="field-input"
                  placeholder="Enter 6-digit OTP"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                />
                <button
                  type="button"
                  className="btn btn-gold"
                  disabled={otpLoading || otpCode.length !== 6}
                  onClick={async () => {
                    setOtpLoading(true);
                    setOtpStatus({ type: "", text: "" });
                    try {
                      await verifyBookingOtp(guestInfo.email.trim(), otpCode);
                      setEmailVerified(true);
                      setErrors((prev) => ({ ...prev, email: "" }));
                      setOtpStatus({ type: "success", text: "Email verified successfully." });
                    } catch (err) {
                      setOtpStatus({ type: "error", text: err.message || "Invalid OTP." });
                    } finally {
                      setOtpLoading(false);
                    }
                  }}
                  style={{ whiteSpace: "nowrap", flexShrink: 0 }}
                >
                  Verify OTP
                </button>
              </div>
            )}
            {otpStatus.text && (
              <span
                style={{
                  display: "block",
                  marginTop: 6,
                  fontSize: 12,
                  color: otpStatus.type === "error" ? "#b91c1c" : "#15803d",
                  fontWeight: 500,
                }}
              >
                {otpStatus.text}
              </span>
            )}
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
