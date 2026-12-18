import React from "react";
import { Printer, Download, X } from "lucide-react";
import voucherLogo from "../assets/hotel-voucher-logo.png";

export default function BookingVoucher({
  open,
  onClose,
  bookingRef,
  hotel,
  guestInfo,
  checkIn,
  checkOut,
  nights,
  guests,
  selectedRooms,
  pricing,
  paymentMethod,
  confirmedBooking,
}) {
  if (!open) return null;

  const hotelName = confirmedBooking?.property_name || hotel?.name || "";
  const hotelAddress = [
    hotel?.address_line1,
    hotel?.city,
    hotel?.state,
    hotel?.postal_code,
  ]
    .filter(Boolean)
    .join(", ");

  const items = Object.values(selectedRooms || {});
  const totalRooms = confirmedBooking?.num_rooms || items.reduce((s, x) => s + x.qty, 0) || 1;
  const subtotal = Number(confirmedBooking?.amount_before_tax ?? pricing?.subtotal ?? 0);
  const tax = Number(confirmedBooking?.tax ?? pricing?.taxes ?? 0);
  const total = Number(confirmedBooking?.total_price ?? pricing?.total ?? 0);
  const isPaid = confirmedBooking?.payment_status === "paid" || paymentMethod !== "hotel";
  const paidAmount = isPaid ? total : 0;
  const balanceAmount = total - paidAmount;
  const bookingDate = new Date().toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const handlePrintOrPdf = () => {
    window.print();
  };

  return (
    <div
      className="voucher-overlay"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,0.55)",
        zIndex: 1000,
        overflowY: "auto",
        padding: "24px 12px",
      }}
    >
      <div
        className="voucher-sheet"
        style={{
          maxWidth: 820,
          margin: "0 auto",
          background: "#fff",
          color: "#1c1917",
          borderRadius: 8,
          padding: "28px 32px",
          boxShadow: "0 20px 50px rgba(0,0,0,0.25)",
          fontSize: 13,
          lineHeight: 1.5,
        }}
      >
        <div
          className="voucher-actions no-print"
          style={{
            display: "flex",
            justifyContent: "flex-end",
            gap: 10,
            marginBottom: 16,
            borderBottom: "1px solid #e5e7eb",
            paddingBottom: 12,
          }}
        >
          <button type="button" className="btn btn-outline" onClick={handlePrintOrPdf}>
            <Printer size={15} /> Print Voucher
          </button>
          <button type="button" className="btn btn-gold" onClick={handlePrintOrPdf}>
            <Download size={15} /> Download PDF
          </button>
          <button type="button" className="btn btn-outline" onClick={onClose} aria-label="Close voucher">
            <X size={15} /> Close
          </button>
        </div>

        {/* Hotel Header */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: 16,
            borderBottom: "2px solid #d6d3d1",
            paddingBottom: 14,
            marginBottom: 16,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <img
              src={hotel?.logo_url || voucherLogo}
              alt={hotelName || "Hotel Logo"}
              style={{ height: 80, width: "auto", maxWidth: 230, objectFit: "contain" }}
            />
            <div>
              <div style={{ fontSize: 20, fontWeight: 700, fontFamily: "var(--font-display)" }}>
                {hotelName}
              </div>
              {hotelAddress && (
                <div style={{ color: "#57534e", fontSize: 12, marginTop: 4 }}>{hotelAddress}</div>
              )}
            </div>
          </div>
          <div style={{ textAlign: "right", fontSize: 12 }}>
            <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 4 }}>Booking Confirmation</div>
            <div>Booking Date: <strong>{bookingDate}</strong></div>
            <div>Booking ID: <strong>{bookingRef}</strong></div>
            <div>Status: <strong>{confirmedBooking?.state || "Confirmed"}</strong></div>
            <div>Source: <strong>Direct Booking Engine</strong></div>
          </div>
        </div>

        <p style={{ margin: "0 0 16px" }}>
          Dear <strong>{confirmedBooking?.customer_name || `${guestInfo?.firstName || ""} ${guestInfo?.lastName || ""}`.trim()}</strong>,
          thank you for making a reservation with us. We are pleased to confirm your booking based on the details below.
        </p>

        {/* Guest & Booking Details */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
            gap: 16,
            marginBottom: 18,
          }}
        >
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead>
              <tr>
                <th colSpan={2} style={{ background: "#f5f5f4", padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>
                  Guest Details
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1", width: "40%" }}>Guest Name</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>
                  {confirmedBooking?.customer_name || `${guestInfo?.firstName || ""} ${guestInfo?.lastName || ""}`.trim()}
                </td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Guest Email</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>
                  {confirmedBooking?.customer_email || guestInfo?.email || "-"}
                </td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Guest Mobile</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>
                  {confirmedBooking?.customer_phone || guestInfo?.phone || "-"}
                </td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Special Requests</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>
                  {guestInfo?.specialRequests || "-"}
                </td>
              </tr>
            </tbody>
          </table>

          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead>
              <tr>
                <th colSpan={2} style={{ background: "#f5f5f4", padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>
                  Booking Details
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1", width: "42%" }}>Check-in Date</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>{checkIn}</td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Check-out Date</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>{checkOut}</td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Nights / Rooms</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>
                  {nights} Night(s) · {totalRooms} Room(s)
                </td>
              </tr>
              <tr>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>Guests</td>
                <td style={{ padding: "5px 8px", border: "1px solid #d6d3d1" }}>
                  {guests?.adults || 1} Adult(s), {guests?.children || 0} Child(ren)
                  {guests?.children > 0 && Array.isArray(guests?.childAges) && guests.childAges.length > 0
                    ? ` (Ages: ${guests.childAges.slice(0, guests.children).join(", ")} yrs)`
                    : ""}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Booking Summary Table */}
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12, marginBottom: 16 }}>
          <thead>
            <tr style={{ background: "#f5f5f4" }}>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>SR</th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>Room Category</th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>Meal Plan</th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>Rooms</th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>Net Cost</th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>
                {pricing?.taxMissing || pricing?.taxRate == null ? "GST" : `GST (${pricing.taxRate}%)`}
              </th>
              <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>Total</th>
            </tr>
          </thead>
          <tbody>
            {items.length > 0 ? (
              items.map((item, idx) => {
                const lineNet = item.plan.pricePerNight * item.qty * nights;
                const taxMissing = pricing?.taxMissing || pricing?.taxRate == null;
                const lineGst = taxMissing ? 0 : Math.round(lineNet * (pricing.taxRate / 100));
                return (
                  <tr key={`${item.room.id}_${item.plan.id}`}>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{idx + 1}</td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{item.room.name}</td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{item.plan.name}</td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>{item.qty}</td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{lineNet.toLocaleString("en-IN")}</td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>
                      {taxMissing ? "Tax configuration missing" : `₹${lineGst.toLocaleString("en-IN")}`}
                    </td>
                    <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{(lineNet + lineGst).toLocaleString("en-IN")}</td>
                  </tr>
                );
              })
            ) : (
              <tr>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>1</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{confirmedBooking?.room_name || "Room"}</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{confirmedBooking?.rate_plan_name || "Standard"}</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>{totalRooms}</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{subtotal.toLocaleString("en-IN")}</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{tax.toLocaleString("en-IN")}</td>
                <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{total.toLocaleString("en-IN")}</td>
              </tr>
            )}
            <tr>
              <td colSpan={6} style={{ padding: "6px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>Net Cost</td>
              <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right", fontWeight: 600 }}>₹{subtotal.toLocaleString("en-IN")}</td>
            </tr>
            <tr>
              <td colSpan={6} style={{ padding: "6px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>
                {pricing?.taxMissing || pricing?.taxRate == null ? "Total GST Amount" : `Total GST Amount (${pricing.taxRate}%)`}
              </td>
              <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right", fontWeight: 600 }}>
                {pricing?.taxMissing || pricing?.taxRate == null ? "Tax configuration missing" : `₹${tax.toLocaleString("en-IN")}`}
              </td>
            </tr>
            <tr>
              <td colSpan={6} style={{ padding: "6px 8px", border: "1px solid #d6d3d1", fontWeight: 700 }}>Payable Amount</td>
              <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right", fontWeight: 700 }}>₹{total.toLocaleString("en-IN")}</td>
            </tr>
            <tr>
              <td colSpan={6} style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>Paid Amount ({confirmedBooking?.payment_status || (isPaid ? "paid" : "unpaid")})</td>
              <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>₹{paidAmount.toLocaleString("en-IN")}</td>
            </tr>
            <tr>
              <td colSpan={6} style={{ padding: "6px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>Balance Amount</td>
              <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right", fontWeight: 600 }}>₹{balanceAmount.toLocaleString("en-IN")}</td>
            </tr>
          </tbody>
        </table>

        {/* Room-wise Guest Details */}
        {(() => {
          const totalAdults = guests?.adults || confirmedBooking?.pax || 1;
          const totalChildren = guests?.children || 0;
          const allChildAges = Array.isArray(guests?.childAges) ? guests.childAges : [];
          const roomCards = [];
          let childOffset = 0;

          for (let rIdx = 0; rIdx < totalRooms; rIdx++) {
            const baseAdults = Math.floor(totalAdults / totalRooms);
            const extraAdult = rIdx < (totalAdults % totalRooms) ? 1 : 0;
            const roomAdults = baseAdults + extraAdult;

            const baseChildren = Math.floor(totalChildren / totalRooms);
            const extraChild = rIdx < (totalChildren % totalRooms) ? 1 : 0;
            const roomChildren = baseChildren + extraChild;
            const roomChildAges = [];
            for (let c = 0; c < roomChildren; c++) {
              roomChildAges.push(allChildAges[childOffset + c]);
            }
            childOffset += roomChildren;

            const roomTitle = items[0]?.room?.name || confirmedBooking?.room_name || "Room";
            roomCards.push({
              roomNumber: rIdx + 1,
              roomTitle,
              adults: roomAdults,
              children: roomChildren,
              childAges: roomChildAges,
            });
          }

          return (
            <div style={{ marginBottom: 16 }}>
              <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 6 }}>
                Room-wise Guest Details
              </div>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                <thead>
                  <tr style={{ background: "#f5f5f4" }}>
                    <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>Room</th>
                    <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>Room Category</th>
                    <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>Adults</th>
                    <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>Children</th>
                    <th style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "left" }}>Child Ages</th>
                  </tr>
                </thead>
                <tbody>
                  {roomCards.map((rc) => (
                    <tr key={rc.roomNumber}>
                      <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", fontWeight: 600 }}>
                        Room {rc.roomNumber}
                      </td>
                      <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>{rc.roomTitle}</td>
                      <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>{rc.adults}</td>
                      <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1", textAlign: "right" }}>{rc.children}</td>
                      <td style={{ padding: "6px 8px", border: "1px solid #d6d3d1" }}>
                        {rc.children > 0
                          ? rc.childAges
                              .map((age, idx) =>
                                age !== undefined && age !== null && age !== ""
                                  ? `Child ${idx + 1}: ${age} ${Number(age) === 1 ? "year" : "years"}`
                                  : `Child ${idx + 1}: Age not provided`
                              )
                              .join(", ")
                          : "-"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        })()}

        {/* Footer */}
        <div style={{ borderTop: "1px solid #d6d3d1", paddingTop: 12, fontSize: 12, color: "#44403c" }}>
          <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
            <div>
              <strong>{hotelName}</strong>
              {hotelAddress ? ` · ${hotelAddress}` : ""}
            </div>
            <div style={{ color: "#b91c1c", fontWeight: 600 }}>
              Check-in: 2:00 PM · Check-out: 12:00 PM
            </div>
          </div>
          <p style={{ margin: "10px 0 4px", fontWeight: 600, textAlign: "center" }}>
            Please provide Govt. Approved Photo Identity Card of all adult guests at the time of check-in.
          </p>
          <p style={{ margin: 0, textAlign: "center", color: "#78716c" }}>
            This is a computer-generated voucher and does not require any signature.
          </p>
        </div>
      </div>
    </div>
  );
}
