import React, { useState, useRef, useEffect } from "react";
import { Users, Search } from "lucide-react";

export default function SearchBar({
  checkIn,
  checkOut,
  nights,
  guests,
  onChangeDates,
  onChangeGuests,
  onSearch,
}) {
  const [popoverOpen, setPopoverOpen] = useState(false);
  const popRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (popRef.current && !popRef.current.contains(e.target)) {
        setPopoverOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    const today = new Date().toISOString().split("T")[0];
  return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const updateCount = (key, delta, min, max) => {
    const nextVal = Math.min(max, Math.max(min, guests[key] + delta));
    if (key === "children") {
      const currentAges = Array.isArray(guests.childAges) ? guests.childAges : [];
      const nextAges =
        nextVal > currentAges.length
          ? [...currentAges, ...Array(nextVal - currentAges.length).fill(5)]
          : currentAges.slice(0, nextVal);
      onChangeGuests({ ...guests, children: nextVal, childAges: nextAges });
      return;
    }
    onChangeGuests({ ...guests, [key]: nextVal });
  };

  const updateChildAge = (index, age) => {
    const currentAges = Array.isArray(guests.childAges)
      ? [...guests.childAges]
      : Array(guests.children).fill(5);
    currentAges[index] = Number(age);
    onChangeGuests({ ...guests, childAges: currentAges });
  };

  const today = new Date().toISOString().split("T")[0];
  return (
    <div className="search-bar-card">
      <div className="search-grid">
        <div className="field-group">
          <label className="field-label" htmlFor="checkin-input">
            Check-in Date
          </label>
          <input
            id="checkin-input"
            type="date"
            min={today}
            className="field-input"
            value={checkIn}
            onChange={(e) => onChangeDates(e.target.value, checkOut)}
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="checkout-input">
            Check-out Date ({nights} {nights === 1 ? "Night" : "Nights"})
          </label>
          <input
            id="checkout-input"
            type="date"
            min={today}
            className="field-input"
            value={checkOut}
            min={checkIn}
            onChange={(e) => onChangeDates(checkIn, e.target.value)}
          />
        </div>

        <div className="field-group" ref={popRef}>
          <span className="field-label">Guests &amp; Rooms</span>
          <button
            type="button"
            className="field-input"
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              cursor: "pointer",
              textAlign: "left",
            }}
            onClick={() => setPopoverOpen((o) => !o)}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <Users size={16} color="var(--text-light)" />
              {guests.adults} Adults, {guests.children} Children &middot; {guests.rooms}{" "}
              {guests.rooms === 1 ? "Room" : "Rooms"}
            </span>
          </button>

          {popoverOpen && (
            <div className="guest-popover">
              <div className="counter-row">
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>Adults</div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-light)" }}>Ages 13+</div>
                </div>
                <div className="counter-controls">
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.adults <= 1}
                    onClick={() => updateCount("adults", -1, 1, 10)}
                  >
                    -
                  </button>
                  <span>{guests.adults}</span>
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.adults >= 10}
                    onClick={() => updateCount("adults", 1, 1, 10)}
                  >
                    +
                  </button>
                </div>
              </div>

              <div className="counter-row">
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>Children</div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-light)" }}>Ages 0–12</div>
                </div>
                <div className="counter-controls">
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.children <= 0}
                    onClick={() => updateCount("children", -1, 0, 8)}
                  >
                    -
                  </button>
                  <span>{guests.children}</span>
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.children >= 8}
                    onClick={() => updateCount("children", 1, 0, 8)}
                  >
                    +
                  </button>
                </div>
              </div>

              {guests.children > 0 && (
                <div
                  style={{
                    padding: "8px 0 10px",
                    borderBottom: "1px solid var(--border)",
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: 8,
                  }}
                >
                  {Array.from({ length: guests.children }).map((_, idx) => {
                    const ageVal = guests.childAges?.[idx] ?? 5;
                    return (
                      <label
                        key={idx}
                        style={{
                          display: "flex",
                          flexDirection: "column",
                          gap: 4,
                          fontSize: "0.75rem",
                          color: "var(--text-light)",
                        }}
                      >
                        <span>Child {idx + 1} Age</span>
                        <select
                          className="field-input"
                          style={{ height: 32, padding: "0 8px", fontSize: "0.82rem" }}
                          value={ageVal}
                          onChange={(e) => updateChildAge(idx, e.target.value)}
                        >
                          {Array.from({ length: 13 }).map((__, age) => (
                            <option key={age} value={age}>
                              {age === 0 ? "Under 1 yr" : `${age} ${age === 1 ? "yr" : "yrs"}`}
                            </option>
                          ))}
                        </select>
                      </label>
                    );
                  })}
                </div>
              )}

              <div className="counter-row">
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>Rooms</div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-light)" }}>Max 5 rooms</div>
                </div>
                <div className="counter-controls">
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.rooms <= 1}
                    onClick={() => updateCount("rooms", -1, 1, 5)}
                  >
                    -
                  </button>
                  <span>{guests.rooms}</span>
                  <button
                    type="button"
                    className="counter-btn"
                    disabled={guests.rooms >= 5}
                    onClick={() => updateCount("rooms", 1, 1, 5)}
                  >
                    +
                  </button>
                </div>
              </div>

              <button
                type="button"
                className="btn btn-primary"
                style={{ width: "100%", marginTop: 10 }}
                onClick={() => setPopoverOpen(false)}
              >
                Done
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          className="btn btn-gold"
          style={{ height: 44, padding: "0 22px" }}
          onClick={onSearch}
        >
          <Search size={16} /> Check Availability
        </button>
      </div>
    </div>
  );
}
