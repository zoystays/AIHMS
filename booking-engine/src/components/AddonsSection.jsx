import React from "react";
import { Plane, Coffee, Sparkles, Clock, Check, Plus } from "lucide-react";
import { ADDONS, HOTEL_INFO } from "../data/hotelData";

const ICON_MAP = {
  Plane,
  Coffee,
  Sparkles,
  Clock,
};

export default function AddonsSection({ selectedAddons, onToggleAddon, totalGuests, nights }) {
  return (
    <section style={{ marginTop: 8 }}>
      <h2 className="section-heading">Enhance Your Stay (Optional Add-ons)</h2>
      <div className="addons-grid">
        {ADDONS.map((addon) => {
          const Icon = ICON_MAP[addon.icon] || Sparkles;
          const isSelected = Boolean(selectedAddons[addon.id]);
          const unitLabel =
            addon.pricingType === "per_guest"
              ? `per guest (${totalGuests} guests)`
              : addon.pricingType === "per_night"
              ? `per night (${nights} nights)`
              : "per stay";

          return (
            <div key={addon.id} className={`addon-card ${isSelected ? "selected" : ""}`}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 6 }}>
                  <div
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: 8,
                      background: "var(--primary-soft)",
                      color: "var(--primary)",
                      display: "grid",
                      placeItems: "center",
                    }}
                  >
                    <Icon size={18} />
                  </div>
                  <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>{addon.name}</div>
                </div>
                <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
                  {addon.description}
                </p>
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  paddingTop: 8,
                  borderTop: "1px solid var(--border)",
                }}
              >
                <div>
                  <span style={{ fontWeight: 700, fontSize: "1rem" }}>
                    {HOTEL_INFO.currency}
                    {addon.price.toLocaleString()}
                  </span>
                  <span style={{ fontSize: "0.76rem", color: "var(--text-light)", marginLeft: 5 }}>
                    {unitLabel}
                  </span>
                </div>

                <button
                  type="button"
                  className={`btn ${isSelected ? "btn-primary" : "btn-outline"}`}
                  style={{ padding: "7px 14px", fontSize: "0.84rem" }}
                  onClick={() => onToggleAddon(addon)}
                >
                  {isSelected ? (
                    <>
                      <Check size={15} /> Added
                    </>
                  ) : (
                    <>
                      <Plus size={15} /> Add
                    </>
                  )}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
