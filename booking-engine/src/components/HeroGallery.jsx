import React, { useState } from "react";
import { Star, MapPin, Images, CheckCircle2, X, ChevronLeft, ChevronRight } from "lucide-react";
import { HOTEL_INFO } from "../data/hotelData";
import { resolveMediaUrl } from "../api/bookingEngineApi";

export default function HeroGallery({ hotel }) {
  const [modalOpen, setModalOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const cms = hotel?.cms || null;
  const cmsGallery =
    Array.isArray(cms?.gallery) && cms.gallery.length > 0
      ? cms.gallery.map((img) => ({ ...img, url: resolveMediaUrl(img.url) }))
      : null;
  const gallery = cmsGallery
    ? cmsGallery
    : cms?.banner_image_url
      ? [
          {
            id: "banner",
            url: resolveMediaUrl(cms.banner_image_url),
            title: cms.banner_title || hotel?.name || "Property Banner",
            category: "Banner",
          },
          ...HOTEL_INFO.gallery.slice(1),
        ]
      : HOTEL_INFO.gallery;
  const hotelName = cms?.hotel_name_override || hotel?.name || HOTEL_INFO.name;
  const hotelAddress = hotel
    ? [cms?.address_override || hotel.address_line1, hotel.city, hotel.state, hotel.postal_code]
        .filter(Boolean)
        .join(", ")
    : HOTEL_INFO.address;
  const hotelCategory = hotel?.category || "5-Star Luxury Resort";
  const checkInTime = cms?.check_in_time || HOTEL_INFO.checkInTime;
  const checkOutTime = cms?.check_out_time || HOTEL_INFO.checkOutTime;
  const highlights =
    Array.isArray(cms?.amenities) && cms.amenities.length > 0 ? cms.amenities : HOTEL_INFO.highlights;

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
            {Array.from({ length: HOTEL_INFO.stars }).map((_, idx) => (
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
          Check-in: <strong>{checkInTime}</strong> &middot; Check-out:{" "}
          <strong>{checkOutTime}</strong>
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
        {cms?.description ||
          cms?.about_text ||
          hotel?.description ||
          (hotel
            ? `Welcome to ${hotelName}, located at ${hotelAddress}. Book directly for best available rates and instant confirmation.`
            : HOTEL_INFO.description)}
      </p>

      <div className="highlights-bar">
        {highlights.map((item) => (
          <span key={item} className="highlight-chip">
            <CheckCircle2 size={14} color={cms?.theme_color || "var(--accent)"} />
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
