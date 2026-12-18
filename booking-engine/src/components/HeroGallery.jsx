import React, { useState } from "react";
import { Star, MapPin, Images, CheckCircle2, X, ChevronLeft, ChevronRight } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

export default function HeroGallery({ hotel }) {
  const [modalOpen, setModalOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const gallery = Array.isArray(hotel?.gallery_images) ? hotel.gallery_images : [];
  const hotelName = hotel?.name || "";
  const hotelAddress = hotel
    ? [hotel.address_line1, hotel.city, hotel.state, hotel.postal_code].filter(Boolean).join(", ")
    : "";
  const hotelCategory = hotel?.category || "";
  const starRating = hotel?.star_rating ? Number(hotel.star_rating) : 0;
  const checkInTime = hotel?.check_in_time || "Not specified";
  const checkOutTime = hotel?.check_out_time || "Not specified";

  const openAt = (idx) => {
    setActiveIndex(idx);
    setModalOpen(true);
  };

  const prev = () => setActiveIndex((i) => (i - 1 + gallery.length) % gallery.length);
  const next = () => setActiveIndex((i) => (i + 1) % gallery.length);

  return (
    <section className="hero-section">
      <div className="hero-top">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
            {starRating > 0 &&
              Array.from({ length: Math.min(5, Math.round(starRating)) }).map((_, idx) => (
                <Star key={idx} size={15} fill="#f59e0b" color="#f59e0b" />
              ))}
            <span style={{ fontSize: "0.8rem", color: "var(--text-light)", fontWeight: 600 }}>
              {hotelCategory}
            </span>
          </div>
          <h1 className="hotel-title">{hotelName}</h1>
          <div className="hotel-meta">
            <span className="rating-pill">
              {HOTEL_INFO.rating} / 5
            </span>
            <span>({HOTEL_INFO.reviewCount.toLocaleString()} verified reviews)</span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <MapPin size={15} /> {hotelAddress}
            </span>
          </div>
        </div>
        <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
          Check-in: <strong>{HOTEL_INFO.checkInTime}</strong> &middot; Check-out:{" "}
          <strong>{HOTEL_INFO.checkOutTime}</strong>
        </div>
      </div>

      <div className="gallery-grid">
        {gallery.slice(0, 5).map((img, idx) => (
          <div
            key={img.id}
            className={`gallery-item ${idx === 0 ? "gallery-main" : ""}`}
            onClick={() => openAt(idx)}
          >
            <img src={img.url} alt={img.title} />
          </div>
        ))}
        <button type="button" className="gallery-more-btn" onClick={() => openAt(0)}>
          <Images size={16} /> View all {gallery.length} photos
        </button>
      </div>

      <p style={{ margin: "14px 0 0", color: "var(--text-muted)", fontSize: "0.94rem" }}>
        {hotel?.description ||
          (hotel
            ? `Welcome to ${hotelName}, located at ${hotelAddress}. Book directly for best available rates and instant confirmation.`
            : HOTEL_INFO.description)}
      </p>

      <div className="highlights-bar">
        {HOTEL_INFO.highlights.map((item) => (
          <span key={item} className="highlight-chip">
            <CheckCircle2 size={14} color="var(--accent)" />
            {item}
          </span>
        ))}
      </div>

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 12,
              }}
            >
              <div>
                <strong>{gallery[activeIndex].title}</strong>
                <span style={{ marginLeft: 8, fontSize: "0.82rem", color: "var(--text-light)" }}>
                  {activeIndex + 1} / {gallery.length}
                </span>
              </div>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: "6px 10px" }}
                onClick={() => setModalOpen(false)}
              >
                <X size={18} />
              </button>
            </div>

            <div style={{ position: "relative", borderRadius: 12, overflow: "hidden" }}>
              <img
                src={gallery[activeIndex].url}
                alt={gallery[activeIndex].title}
                style={{ width: "100%", maxHeight: "62vh", objectFit: "cover" }}
              />
              <button
                type="button"
                onClick={prev}
                className="btn btn-outline"
                style={{
                  position: "absolute",
                  left: 12,
                  top: "50%",
                  transform: "translateY(-50%)",
                  padding: "8px",
                  borderRadius: "50%",
                }}
              >
                <ChevronLeft size={20} />
              </button>
              <button
                type="button"
                onClick={next}
                className="btn btn-outline"
                style={{
                  position: "absolute",
                  right: 12,
                  top: "50%",
                  transform: "translateY(-50%)",
                  padding: "8px",
                  borderRadius: "50%",
                }}
              >
                <ChevronRight size={20} />
              </button>
            </div>

            <div style={{ display: "flex", gap: 8, marginTop: 12, overflowX: "auto" }}>
              {gallery.map((g, i) => (
                <img
                  key={g.id}
                  src={g.url}
                  alt={g.title}
                  onClick={() => setActiveIndex(i)}
                  style={{
                    width: 84,
                    height: 58,
                    objectFit: "cover",
                    borderRadius: 8,
                    cursor: "pointer",
                    border: i === activeIndex ? "2px solid var(--primary)" : "2px solid transparent",
                    opacity: i === activeIndex ? 1 : 0.65,
                  }}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
