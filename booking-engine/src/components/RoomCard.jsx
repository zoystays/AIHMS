import React from "react";
import { Users, Maximize2, BedDouble, Plus, Minus } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

export default function RoomCard({ room, selectedRooms, onUpdateRoomQty }) {
  const availBadgeClass =
    room.availableCount <= 2 ? "badge badge-warning" : "badge badge-success";

  return (
    <article className="card room-card">
      <div className="room-image-wrap">
        <img src={room.image} alt={room.name} />
        <span className={`room-avail-badge ${availBadgeClass}`}>
          {room.availableCount === 1
            ? "Only 1 room left"
            : `${room.availableCount} rooms available`}
        </span>
      </div>

      <div className="room-body">
        <div className="room-header">
          <h3 className="room-title">{room.name}</h3>
        </div>

        <div className="room-specs">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <Maximize2 size={14} /> {room.size}
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <BedDouble size={14} /> {room.bedType}
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <Users size={14} /> Max {room.maxAdults} Adults, {room.maxChildren} Child
          </span>
        </div>

        <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-muted)" }}>
          {room.description}
        </p>

        <div className="room-amenities">
          {room.amenities.map((am) => (
            <span key={am} className="amenity-tag">
              {am}
            </span>
          ))}
        </div>

        <div className="rate-plans-list">
          {room.ratePlans.map((plan) => {
            const key = `${room.id}__${plan.id}`;
            const qty = selectedRooms[key]?.qty || 0;
            const totalSelectedForRoom = Object.values(selectedRooms)
              .filter((item) => item.room.id === room.id)
              .reduce((sum, item) => sum + item.qty, 0);
            const canAddMore = totalSelectedForRoom < room.availableCount;

            return (
              <div key={plan.id} className={`rate-plan-row ${qty > 0 ? "selected" : ""}`}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: "0.94rem" }}>{plan.name}</div>
                  <ul className="rate-perks">
                    {plan.perks.map((perk) => (
                      <li key={perk}>{perk}</li>
                    ))}
                  </ul>
                </div>

                <div className="rate-price-box">
                  <div style={{ textAlign: "right" }}>
                    <div className="price-strike">
                      {HOTEL_INFO.currency}
                      {plan.originalPrice.toLocaleString()}
                    </div>
                    <div className="price-main">
                      {HOTEL_INFO.currency}
                      {plan.pricePerNight.toLocaleString()}
                    </div>
                    <div className="price-unit">per night + taxes</div>
                  </div>

                  {qty === 0 ? (
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!canAddMore}
                      onClick={() => onUpdateRoomQty(room, plan, 1)}
                    >
                      Select
                    </button>
                  ) : (
                    <div className="counter-controls">
                      <button
                        type="button"
                        className="counter-btn"
                        aria-label="Decrease room quantity"
                        onClick={() => onUpdateRoomQty(room, plan, -1)}
                      >
                        <Minus size={14} />
                      </button>
                      <span style={{ fontWeight: 700, minWidth: 18, textAlign: "center" }}>
                        {qty}
                      </span>
                      <button
                        type="button"
                        className="counter-btn"
                        aria-label="Increase room quantity"
                        disabled={!canAddMore}
                        onClick={() => onUpdateRoomQty(room, plan, 1)}
                      >
                        <Plus size={14} />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </article>
  );
}
