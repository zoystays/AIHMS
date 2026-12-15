export const HOTEL_INFO = {
  name: "The Aurelia Grand Resort & Spa",
  tagline: "Contemporary Luxury in the Heart of the City",
  stars: 5,
  rating: 4.8,
  reviewCount: 1248,
  address: "42 Marine Drive, Colaba, Mumbai 400001, India",
  phone: "+91 22 6612 8800",
  email: "reservations@aureliagrand.com",
  checkInTime: "2:00 PM",
  checkOutTime: "12:00 PM",
  currency: "₹",
  taxRate: 0.12, // 12% GST
  description:
    "Overlooking the tranquil bay, The Aurelia Grand Resort & Spa blends timeless coastal elegance with modern hospitality. Enjoy spacious suites, an infinity pool, award-winning dining, and curated wellness experiences.",
  highlights: [
    "Free High-Speed Wi-Fi",
    "Infinity Pool & Spa",
    "24/7 Concierge",
    "Airport Shuttle",
    "Complimentary Parking",
    "Fine Dining Restaurant",
  ],
  gallery: [
    {
      id: "g1",
      url: "https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80",
      title: "Resort Exterior & Infinity Pool",
      category: "Exterior",
    },
    {
      id: "g2",
      url: "https://images.unsplash.com/photo-1582719478250-c89cae4dc85b?auto=format&fit=crop&w=900&q=80",
      title: "Presidential Suite Living Area",
      category: "Rooms",
    },
    {
      id: "g3",
      url: "https://images.unsplash.com/photo-1590490360182-c33d57733427?auto=format&fit=crop&w=900&q=80",
      title: "Deluxe King Bedroom",
      category: "Rooms",
    },
    {
      id: "g4",
      url: "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=900&q=80",
      title: "Saffron & Sea Fine Dining",
      category: "Dining",
    },
    {
      id: "g5",
      url: "https://images.unsplash.com/photo-1540555700478-4be289fbecef?auto=format&fit=crop&w=900&q=80",
      title: "Aurelia Wellness Spa",
      category: "Spa",
    },
    {
      id: "g6",
      url: "https://images.unsplash.com/photo-1571896349842-33c89424de2d?auto=format&fit=crop&w=900&q=80",
      title: "Poolside Lounge",
      category: "Amenities",
    },
  ],
};

export const ROOMS = [
  {
    id: "deluxe-king",
    name: "Deluxe King Room",
    description:
      "Thoughtfully designed room with plush king-size bedding, floor-to-ceiling windows, and a marble rain shower.",
    size: "340 sq.ft",
    bedType: "1 King Bed",
    maxAdults: 2,
    maxChildren: 1,
    availableCount: 5,
    image:
      "https://images.unsplash.com/photo-1590490360182-c33d57733427?auto=format&fit=crop&w=800&q=80",
    amenities: ["City View", "Free Wi-Fi", "Rain Shower", "Smart TV", "Mini Bar"],
    ratePlans: [
      {
        id: "dk-ro",
        name: "Room Only",
        perks: ["Free cancellation until 24h before check-in", "Pay at hotel or online"],
        pricePerNight: 6500,
        originalPrice: 7800,
      },
      {
        id: "dk-bb",
        name: "Bed & Breakfast",
        perks: ["Daily buffet breakfast for 2", "Free cancellation until 24h before check-in"],
        pricePerNight: 7600,
        originalPrice: 9000,
      },
    ],
  },
  {
    id: "executive-twin",
    name: "Executive Twin Room",
    description:
      "Ideal for business travelers or friends, featuring two ergonomic twin beds, a dedicated work desk, and lounge access.",
    size: "380 sq.ft",
    bedType: "2 Twin Beds",
    maxAdults: 2,
    maxChildren: 1,
    availableCount: 3,
    image:
      "https://images.unsplash.com/photo-1595576508898-0ad5c879a061?auto=format&fit=crop&w=800&q=80",
    amenities: ["Work Desk", "Club Lounge Access", "Free Wi-Fi", "Espresso Machine"],
    ratePlans: [
      {
        id: "et-ro",
        name: "Room Only",
        perks: ["Club Lounge evening tea", "Free cancellation until 24h before check-in"],
        pricePerNight: 7400,
        originalPrice: 8600,
      },
      {
        id: "et-bb",
        name: "Bed & Breakfast",
        perks: ["Daily buffet breakfast for 2", "Club Lounge access", "Late checkout (subject to availability)"],
        pricePerNight: 8500,
        originalPrice: 9900,
      },
    ],
  },
  {
    id: "premier-bay-suite",
    name: "Premier Bay View Suite",
    description:
      "Expansive suite with a separate living room, private balcony overlooking the bay, and soaking tub.",
    size: "620 sq.ft",
    bedType: "1 King Bed + Sofa Bed",
    maxAdults: 3,
    maxChildren: 2,
    availableCount: 2,
    image:
      "https://images.unsplash.com/photo-1582719478250-c89cae4dc85b?auto=format&fit=crop&w=800&q=80",
    amenities: ["Panoramic Bay View", "Private Balcony", "Soaking Tub", "Butler Service"],
    ratePlans: [
      {
        id: "pbs-bb",
        name: "Bed & Breakfast",
        perks: ["Daily buffet breakfast", "Complimentary airport pickup (one way)", "Free cancellation"],
        pricePerNight: 12800,
        originalPrice: 15000,
      },
      {
        id: "pbs-hb",
        name: "Half Board (Breakfast + Dinner)",
        perks: ["Daily breakfast & 3-course dinner", "Complimentary spa access", "Free cancellation"],
        pricePerNight: 15400,
        originalPrice: 17800,
      },
    ],
  },
  {
    id: "family-grand-suite",
    name: "Family Grand Two-Bedroom Suite",
    description:
      "Two interconnected bedrooms with a spacious dining & lounge area, crafted for families seeking comfort and privacy.",
    size: "920 sq.ft",
    bedType: "1 King Bed + 2 Twin Beds",
    maxAdults: 4,
    maxChildren: 3,
    availableCount: 1,
    image:
      "https://images.unsplash.com/photo-1578683010236-d716f9a3f461?auto=format&fit=crop&w=800&q=80",
    amenities: ["2 Bedrooms", "Dining Area", "Kids Welcome Kit", "2 Bathrooms", "Balcony"],
    ratePlans: [
      {
        id: "fgs-bb",
        name: "Bed & Breakfast",
        perks: ["Daily breakfast for up to 4 guests", "Kids eat free (under 6)", "Free cancellation"],
        pricePerNight: 18500,
        originalPrice: 21500,
      },
    ],
  },
];

export const ADDONS = [
  {
    id: "airport-pickup",
    name: "Private Airport Transfer (Sedan)",
    description: "Chauffeur-driven luxury sedan pickup from the airport directly to the hotel.",
    price: 1800,
    pricingType: "per_stay", // per_stay | per_night | per_guest
    icon: "Plane",
  },
  {
    id: "breakfast-buffet",
    name: "Gourmet Breakfast Buffet",
    description: "International & local breakfast spread at Saffron & Sea.",
    price: 850,
    pricingType: "per_guest",
    icon: "Coffee",
  },
  {
    id: "spa-ritual",
    name: "60-Min Aromatherapy Spa Ritual",
    description: "Rejuvenating full-body massage at Aurelia Wellness Spa.",
    price: 3200,
    pricingType: "per_stay",
    icon: "Sparkles",
  },
  {
    id: "late-checkout",
    name: "Guaranteed Late Check-out (4:00 PM)",
    description: "Relax longer with a guaranteed late check-out until 4:00 PM.",
    price: 1500,
    pricingType: "per_stay",
    icon: "Clock",
  },
];

export const PROMO_CODES = {
  WELCOME10: { discountPercent: 10, label: "10% Welcome Discount" },
  STAYMORE: { discountPercent: 15, label: "15% Extended Stay Offer" },
};

export const PAYMENT_METHODS = [
  {
    id: "card",
    name: "Credit / Debit Card",
    description: "Visa, Mastercard, RuPay, American Express",
  },
  {
    id: "upi",
    name: "UPI / QR Payment",
    description: "Google Pay, PhonePe, Paytm, BHIM UPI",
  },
  {
    id: "hotel",
    name: "Pay at Hotel",
    description: "No prepayment required. Pay during check-in.",
  },
];
