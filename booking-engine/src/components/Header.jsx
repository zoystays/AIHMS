import React, { useState } from "react";
import { Phone, Mail, Check, MapPin } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";
import { resolveMediaUrl } from "../api/bookingEngineApi";

const STEPS = [
  { id: 1, label: "1. Select Rooms" },
  { id: 3, label: "2. Guest & Payment" },
  { id: 4, label: "3. Confirmation" },
];

export default function Header({ currentStep, onStepClick, hotel, hotelNotFound = false }) {
  const cms = hotel?.cms || null;
  const hotelName = cms?.hotel_name_override || hotel?.name || (hotelNotFound ? "Direct Booking Engine" : "Loading...");
  const hotelLocation = hotel ? `${hotel.city}, ${hotel.state}` : "Official Direct Booking";
  const initials = hotelName
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("") || "HT";

  return (
    <header className="site-header">
      <div className="container header-inner">
        <div className="brand">
          {cms?.logo_url ? (
            <img
              src={resolveMediaUrl(cms.logo_url)}
              alt={hotelName}
              className="brand-mark"
              style={{ objectFit: "cover" }}
            />
          ) : (
            <div
              className="brand-mark"
              style={cms?.theme_color ? { background: cms.theme_color } : undefined}
            >
              {initials}
            </div>
          )}
          <div>
            <div className="brand-name">{hotelName}</div>
            <div className="brand-sub" style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <MapPin size={12} color={cms?.theme_color || "var(--gold)"} />
              <span>{cms?.tagline || `${hotelLocation} · Official Direct Booking`}</span>
            </div>
          </div>
        </div>

        <div className="header-right">
          {(cms?.contact_phone || cms?.contact_email || !hotel) && (
            <div className="header-contact">
              {(cms?.contact_phone || !hotel) && (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Phone size={14} color={cms?.theme_color || "var(--gold)"} />{" "}
                  {cms?.contact_phone || HOTEL_INFO.phone}
                </span>
              )}
              {(cms?.contact_email || !hotel) && (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Mail size={14} color={cms?.theme_color || "var(--gold)"} />{" "}
                  {cms?.contact_email || HOTEL_INFO.email}
                </span>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="container" style={{ borderTop: "1px solid var(--border)" }}>
        <nav className="stepper" aria-label="Booking progress">
          {STEPS.map((step) => {
            const isActive = currentStep === step.id;
            const isDone = currentStep > step.id;
            const canClick = isDone && currentStep < 4;
            return (
              <button
                key={step.id}
                type="button"
                className={`step-pill ${isActive ? "active" : ""} ${isDone ? "done" : ""}`}
                onClick={() => canClick && onStepClick(step.id)}
                disabled={!canClick && !isActive}
                style={{ cursor: canClick ? "pointer" : "default" }}
              >
                {isDone && <Check size={14} />}
                {step.label}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
