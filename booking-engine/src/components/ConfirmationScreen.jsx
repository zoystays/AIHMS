import React, { useState } from "react";
import { CheckCircle2, FileText, Printer, RotateCcw, X } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

const thStyle = {
  border: "1px solid #d4d4d8",
  padding: "8px 10px",
  textAlign: "left",
  fontSize: "0.82rem",
  fontWeight: 700,
  background: "#f4f4f5",
  color: "#18181b",
};

const tdStyle = {
  border: "1px solid #d4d4d8",
  padding: "8px 10px",
  fontSize: "0.82rem",
  color: "#27272a",
};

export default function ConfirmationScreen({
  hotel,
  confirmedBooking,
  bookingRef,
  checkIn,
  checkOut,
  nights,
  guests,
  selectedRooms,
  pricing,
  guestInfo,
  paymentMethod,
  onNewBooking,
}) {
  const [showVoucher, setShowVoucher] = useState(false);
  const roomItems = Object.values(selectedRooms);
  const hotelName = hotel?.name || HOTEL_INFO.name;
  const hotelLocation = hotel ? `${hotel.city}, ${hotel.state}` : HOTEL_INFO.location;
  const guestName = `${guestInfo.firstName || ""} ${guestInfo.lastName || ""}`.trim() || "Guest";
  const totalRooms = roomItems.reduce((sum, item) => sum + item.qty, 0) || guests.rooms || 1;

  const initials =
    hotelName
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("") || "HT";

  const bookingDate = new Date().toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const netCost = Number(pricing?.subtotal || 0);
  const gstAmount = Number(pricing?.taxes || 0);
  const payableAmount = Number(pricing?.total || 0);
  const isPaidNow = paymentMethod === "now" || paymentMethod === "card" || paymentMethod === "upi";
  const paidAmount = isPaidNow ? payableAmount : 0;
  const balanceAmount = payableAmount - paidAmount;

  const childAgesText =
    guests.children > 0 && Array.isArray(guests.childAges) && guests.childAges.length > 0
      ? guests.childAges.slice(0, guests.children).map((a) => `${a}y`).join(", ")
      : "-";

  return (
    <div style={{ maxWidth: 780, margin: "24px auto 60px" }}>
      <div className="card" style={{ padding: 32, textAlign: "center" }}>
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
          Thank you, <strong>{guestName}</strong>. Your reservation at{" "}
          <strong>{hotelName}</strong> is confirmed.
        </p>
        <div
          className="badge badge-primary"
          style={{ marginTop: 12, fontSize: "0.9rem", padding: "6px 14px" }}
        >
          Booking ID: {bookingRef}
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
            gap: 12,
            background: "var(--surface-alt)",
            border: "1px solid var(--border)",
            borderRadius: 10,
            padding: 16,
            margin: "22px 0",
            fontSize: "0.88rem",
            textAlign: "left",
          }}
        >
          <div>
            <div style={{ color: "var(--text-light)", fontSize: "0.75rem" }}>CHECK-IN</div>
            <strong>{checkIn}</strong>
          </div>
          <div>
            <div style={{ color: "var(--text-light)", fontSize: "0.75rem" }}>CHECK-OUT</div>
            <strong>{checkOut}</strong>
          </div>
          <div>
            <div style={{ color: "var(--text-light)", fontSize: "0.75rem" }}>GUESTS &amp; STAY</div>
            <strong>
              {guests.adults}A, {guests.children}C &middot; {nights} {nights === 1 ? "Night" : "Nights"}
            </strong>
          </div>
          <div>
            <div style={{ color: "var(--text-light)", fontSize: "0.75rem" }}>TOTAL PAYABLE</div>
            <strong>
              {HOTEL_INFO.currency}
              {payableAmount.toLocaleString("en-IN")}
            </strong>
          </div>
        </div>

        <div style={{ display: "flex", gap: 12, justifyContent: "center", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-gold" onClick={() => setShowVoucher(true)}>
            <FileText size={16} /> View Voucher
          </button>
          <button type="button" className="btn btn-primary" onClick={onNewBooking}>
            <RotateCcw size={16} /> Book Another Stay
          </button>
        </div>
      </div>

      {showVoucher && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0, 0, 0, 0.55)",
            zIndex: 100,
            overflowY: "auto",
            padding: "24px 16px",
          }}
          onClick={() => setShowVoucher(false)}
        >
          <div
            style={{ maxWidth: 880, margin: "0 auto" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div
              id="printable-voucher"
              className="card"
              style={{
                padding: "28px 32px",
                background: "#fff",
                border: "1px solid #e4e4e7",
                borderRadius: 10,
                position: "relative",
              }}
            >
              <style>{`
                @page { size: A4; margin: 12mm; }
                @media print {
                  body * { visibility: hidden !important; }
                  #printable-voucher, #printable-voucher * { visibility: visible !important; }
                  #printable-voucher {
                    position: absolute !important;
                    left: 0 !important;
                    top: 0 !important;
                    width: 100% !important;
                    border: none !important;
                    box-shadow: none !important;
                    padding: 0 !important;
                  }
                  .no-print { display: none !important; }
                }
              `}</style>
        {/* Voucher Header */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: 16,
            paddingBottom: 16,
            borderBottom: "1px solid #d4d4d8",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            {hotel?.logo_url ? (
              <img
                src={hotel.logo_url}
                alt={hotelName}
                style={{ width: 48, height: 48, objectFit: "contain", borderRadius: 8 }}
              />
            ) : (
              <div className="brand-mark">{initials}</div>
            )}
            <div>
              <h1 style={{ margin: 0, fontSize: "1.4rem", fontWeight: 700, letterSpacing: "0.02em" }}>
                {hotelName.toUpperCase()}
              </h1>
              <div style={{ fontSize: "0.82rem", color: "#52525b", marginTop: 4 }}>
                {hotelLocation.toUpperCase()}
              </div>
            </div>
          </div>
          <div style={{ textAlign: "right", fontSize: "0.82rem", lineHeight: 1.6 }}>
            <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>Booking Confirmation</div>
            <div>
              Booking Date: <strong>{bookingDate}</strong>
            </div>
            <div>
              Booking ID: <strong>{bookingRef}</strong>
            </div>
            <div>
              Status: <strong>{confirmedBooking?.status || "new"}</strong>
            </div>
            <div>
              Source: <strong>Direct Booking Engine</strong>
            </div>
          </div>
        </div>

        {/* Greeting */}
        <p style={{ margin: "16px 0", fontSize: "0.88rem", color: "#27272a", lineHeight: 1.5 }}>
          Dear <strong>{guestName}</strong>, thank you for making a reservation with us. We are pleased to
          confirm your booking based on the details below.
        </p>

        {/* Guest & Booking Details */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
            gap: 16,
            marginBottom: 18,
          }}
        >
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th colSpan={2} style={thStyle}>
                  Guest Details
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td style={{ ...tdStyle, width: "42%" }}>Guest Name</td>
                <td style={{ ...tdStyle, fontWeight: 600 }}>{guestName}</td>
              </tr>
              <tr>
                <td style={tdStyle}>Guest Email</td>
                <td style={tdStyle}>{guestInfo.email || "-"}</td>
              </tr>
              <tr>
                <td style={tdStyle}>Guest Mobile</td>
                <td style={tdStyle}>{guestInfo.phone || "-"}</td>
              </tr>
              <tr>
                <td style={tdStyle}>Special Requests</td>
                <td style={tdStyle}>{guestInfo.specialRequests?.trim() || "-"}</td>
              </tr>
            </tbody>
          </table>

          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th colSpan={2} style={thStyle}>
                  Booking Details
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td style={{ ...tdStyle, width: "42%" }}>Check-in Date</td>
                <td style={{ ...tdStyle, fontWeight: 600 }}>{checkIn}</td>
              </tr>
              <tr>
                <td style={tdStyle}>Check-out Date</td>
                <td style={{ ...tdStyle, fontWeight: 600 }}>{checkOut}</td>
              </tr>
              <tr>
                <td style={tdStyle}>Nights / Rooms</td>
                <td style={tdStyle}>
                  {nights} Night(s) &middot; {totalRooms} Room(s)
                </td>
              </tr>
              <tr>
                <td style={tdStyle}>Guests</td>
                <td style={tdStyle}>
                  {guests.adults} Adult(s), {guests.children} Child(ren)
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Room & Pricing Table */}
        <div style={{ overflowX: "auto", marginBottom: 20 }}>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th style={thStyle}>SR</th>
                <th style={thStyle}>Room Category</th>
                <th style={thStyle}>Meal Plan</th>
                <th style={{ ...thStyle, textAlign: "right" }}>Rooms</th>
                <th style={{ ...thStyle, textAlign: "right" }}>Net Cost</th>
                <th style={{ ...thStyle, textAlign: "right" }}>GST</th>
                <th style={{ ...thStyle, textAlign: "right" }}>Total</th>
              </tr>
            </thead>
            <tbody>
              {roomItems.map(({ room, plan, qty }, idx) => {
                const lineNet = plan.pricePerNight * qty * nights;
                const slab = plan.pricePerNight > 7500 ? 0.18 : 0.05;
                const lineGst = Math.round(lineNet * slab);
                const lineTotal = lineNet + lineGst;
                return (
                  <tr key={`${room.id}__${plan.id}`}>
                    <td style={tdStyle}>{idx + 1}</td>
                    <td style={tdStyle}>{room.name}</td>
                    <td style={tdStyle}>{plan.name}</td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>{qty}</td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>
                      {HOTEL_INFO.currency}
                      {lineNet.toLocaleString("en-IN")}
                    </td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>
                      {HOTEL_INFO.currency}
                      {lineGst.toLocaleString("en-IN")}
                    </td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>
                      {HOTEL_INFO.currency}
                      {lineTotal.toLocaleString("en-IN")}
                    </td>
                  </tr>
                );
              })}
              <tr>
                <td colSpan={6} style={{ ...tdStyle, fontWeight: 700 }}>
                  Net Cost
                </td>
                <td style={{ ...tdStyle, textAlign: "right", fontWeight: 600 }}>
                  {HOTEL_INFO.currency}
                  {netCost.toLocaleString("en-IN")}
                </td>
              </tr>
              <tr>
                <td colSpan={6} style={{ ...tdStyle, fontWeight: 700 }}>
                  Total GST Amount
                </td>
                <td style={{ ...tdStyle, textAlign: "right", fontWeight: 600 }}>
                  {HOTEL_INFO.currency}
                  {gstAmount.toLocaleString("en-IN")}
                </td>
              </tr>
              <tr>
                <td colSpan={6} style={{ ...tdStyle, fontWeight: 700 }}>
                  Payable Amount
                </td>
                <td style={{ ...tdStyle, textAlign: "right", fontWeight: 700 }}>
                  {HOTEL_INFO.currency}
                  {payableAmount.toLocaleString("en-IN")}
                </td>
              </tr>
              <tr>
                <td colSpan={6} style={tdStyle}>
                  Paid Amount ({isPaidNow ? "paid" : "unpaid"})
                </td>
                <td style={{ ...tdStyle, textAlign: "right" }}>
                  {HOTEL_INFO.currency}
                  {paidAmount.toLocaleString("en-IN")}
                </td>
              </tr>
              <tr>
                <td colSpan={6} style={{ ...tdStyle, fontWeight: 700 }}>
                  Balance Amount
                </td>
                <td style={{ ...tdStyle, textAlign: "right", fontWeight: 700 }}>
                  {HOTEL_INFO.currency}
                  {balanceAmount.toLocaleString("en-IN")}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Room-wise Guest Details */}
        <div style={{ marginBottom: 20 }}>
          <div style={{ fontWeight: 700, fontSize: "0.9rem", marginBottom: 8 }}>
            Room-wise Guest Details
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={thStyle}>Room</th>
                  <th style={thStyle}>Room Category</th>
                  <th style={{ ...thStyle, textAlign: "right" }}>Adults</th>
                  <th style={{ ...thStyle, textAlign: "right" }}>Children</th>
                  <th style={thStyle}>Child Ages</th>
                </tr>
              </thead>
              <tbody>
                {roomItems.map(({ room, plan }, idx) => (
                  <tr key={`guest-${room.id}__${plan.id}`}>
                    <td style={tdStyle}>Room {idx + 1}</td>
                    <td style={tdStyle}>{room.name}</td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>{guests.adults}</td>
                    <td style={{ ...tdStyle, textAlign: "right" }}>{guests.children}</td>
                    <td style={tdStyle}>{childAgesText}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Voucher Footer */}
        <div style={{ borderTop: "1px solid #d4d4d8", paddingTop: 14, fontSize: "0.82rem" }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: 8,
              marginBottom: 10,
            }}
          >
            <div>
              <strong>{hotelName.toUpperCase()}</strong> &middot; {hotelLocation.toUpperCase()}
            </div>
            <div style={{ color: "#b91c1c", fontWeight: 600 }}>
              Check-in: {HOTEL_INFO.checkInTime} &middot; Check-out: {HOTEL_INFO.checkOutTime}
            </div>
          </div>
          <div style={{ textAlign: "center", fontWeight: 600, color: "#18181b", marginBottom: 4 }}>
            Please provide Govt. Approved Photo Identity Card of all adult guests at the time of check-in.
          </div>
          <div style={{ textAlign: "center", color: "#71717a", fontSize: "0.78rem" }}>
            This is a computer-generated voucher and does not require any signature.
          </div>
        </div>
      </div>

      {/* Action Buttons */}
      <div className="no-print" style={{ display: "flex", gap: 12, justifyContent: "center", marginTop: 18 }}>
        <button type="button" className="btn btn-outline" onClick={() => window.print()}>
          <Printer size={16} /> Print Voucher
        </button>
        <button type="button" className="btn btn-primary" onClick={() => setShowVoucher(false)}>
          <X size={16} /> Close
        </button>
      </div>
          </div>
        </div>
      )}
    </div>
  );
}
