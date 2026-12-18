import React, { useState } from "react";
import { Star, MapPin, Images, CheckCircle2, X, ChevronLeft, ChevronRight } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";

export default function HeroGallery({ hotel }) {
  const [modalOpen, setModalOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const hotelName = hotel?.name || "";
  const DEFAULT_GALLERY = [
    {
      id: "def-1",
      url: "https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80",
      title: `${hotelName} Exterior`,
    },
    {
      id: "def-2",
      url: "https://images.unsplash.com/photo-1582719478250-c89cae4dc85b?auto=format&fit=crop&w=900&q=80",
      title: "Luxury Suite",
    },
    {
      id: "def-3",
      url: "https://images.unsplash.com/photo-1590490360182-c33d57733427?auto=format&fit=crop&w=900&q=80",
      title: "Deluxe Room",
    },
    {
      id: "def-4",
      url: "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=900&q=80",
      title: "Dining",
    },
    {
      id: "def-5",
      url: "https://images.unsplash.com/photo-1571896349842-33c89424de2d?auto=format&fit=crop&w=900&q=80",
      title: "Pool & Lounge",
    },
  ];
  const apiBase = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
  const rawGallery = Array.isArray(hotel?.gallery_images) ? hotel.gallery_images : [];
  const uploadedGallery = rawGallery.map((img) => ({
    ...img,
    url: img?.url && img.url.startsWith("/api/") ? `${apiBase}${img.url}` : img?.url,
  }));
  const gallery = uploadedGallery.length > 0 ? uploadedGallery : DEFAULT_GALLERY;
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

      {gallery.length > 0 ? (
        <div className="gallery-grid">
          {gallery.slice(0, 5).map((img, idx) => (
            <div
              key={img.id || idx}
              className={`gallery-item ${idx === 0 ? "gallery-main" : ""}`}
              onClick={() => openAt(idx)}
            >
              <img src={img.url} alt={img.title || hotelName} />
            </div>
          ))}
          <button type="button" className="gallery-more-btn" onClick={() => openAt(0)}>
            <Images size={16} /> View all {gallery.length} photos
          </button>
        </div>
      ) : (
        <div
          style={{
            border: "1px dashed #d6d3d1",
            borderRadius: "14px",
            padding: "40px 20px",
            textAlign: "center",
            color: "var(--text-muted)",
            background: "#fafaf9",
            marginTop: "12px",
          }}
        >
          <Images size={28} style={{ opacity: 0.5, marginBottom: "8px" }} />
          <div style={{ fontWeight: 600, color: "var(--text-main)", fontSize: "0.95rem" }}>
            No gallery photos available
          </div>
          <div style={{ fontSize: "0.85rem", marginTop: "4px" }}>
            Photos for {hotelName} will appear here once uploaded.
          </div>
        </div>
      )}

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
