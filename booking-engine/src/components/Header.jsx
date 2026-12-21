import React, { useState } from "react";
import { Phone, Mail, Check, MapPin } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

const STEPS = [
  { id: 1, label: "1. Select Rooms" },
  { id: 3, label: "2. Guest & Payment" },
  { id: 4, label: "3. Confirmation" },
];

export default function Header({ currentStep, onStepClick, hotel, hotelNotFound = false }) {
  const hotelName = hotel?.name || (hotelNotFound ? "Direct Booking Engine" : "Loading...");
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
          <div className="brand-mark">{initials}</div>
          <div>
            <div className="brand-name" style={{ fontSize: "1.35rem", fontWeight: 700 }}>{hotelName}</div>
            <div className="brand-sub" style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <MapPin size={12} color="var(--gold)" />
              <span>{hotelLocation} &middot; Official Direct Booking</span>
            </div>
          </div>
        </div>

        <div className="header-right">
          {!hotel && (
            <div className="header-contact">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Phone size={14} color="var(--gold)" /> {HOTEL_INFO.phone}
              </span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Mail size={14} color="var(--gold)" /> {HOTEL_INFO.email}
              </span>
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
