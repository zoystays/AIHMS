-- Phase A PMS Enhancements (Additive-Only Migration)
-- Target DB: apiaihms_db
-- 1. Booking Through source tracking on bookings
ALTER TABLE bookings
  ADD COLUMN IF NOT EXISTS booking_through VARCHAR(40) NULL DEFAULT NULL;

-- 2. Append-only / versioned Reservation Remarks history
CREATE TABLE IF NOT EXISTS reservation_remarks (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  property_id BIGINT UNSIGNED NOT NULL,
  booking_id INT NOT NULL,
  parent_remark_id INT NULL DEFAULT NULL,
  remark_text TEXT NOT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_by_user_id INT NULL DEFAULT NULL,
  created_by_name VARCHAR(120) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_res_remarks_prop_booking (property_id, booking_id),
  CONSTRAINT fk_res_remarks_property FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE,
  CONSTRAINT fk_res_remarks_booking FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Multiple Occupied Guests per Reservation
CREATE TABLE IF NOT EXISTS reservation_guests (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  property_id BIGINT UNSIGNED NOT NULL,
  booking_id INT NOT NULL,
  is_primary TINYINT(1) NOT NULL DEFAULT 0,
  guest_type VARCHAR(20) NOT NULL DEFAULT 'adult',
  full_name VARCHAR(150) NOT NULL,
  age INT NULL DEFAULT NULL,
  date_of_birth DATE NULL DEFAULT NULL,
  phone_number VARCHAR(30) NULL DEFAULT NULL,
  address TEXT NULL DEFAULT NULL,
  photo_path VARCHAR(500) NULL DEFAULT NULL,
  photo_consent TINYINT(1) NOT NULL DEFAULT 0,
  photo_consent_at DATETIME NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_res_guests_prop_booking (property_id, booking_id),
  CONSTRAINT fk_res_guests_property FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE,
  CONSTRAINT fk_res_guests_booking FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Guest Identity Proof Documents (Private Storage Metadata)
CREATE TABLE IF NOT EXISTS guest_id_documents (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  property_id BIGINT UNSIGNED NOT NULL,
  booking_id INT NOT NULL,
  guest_id INT NOT NULL,
  doc_type VARCHAR(40) NOT NULL,
  doc_number_masked VARCHAR(64) NULL DEFAULT NULL,
  file_path VARCHAR(500) NOT NULL,
  mime_type VARCHAR(100) NOT NULL,
  file_size INT NOT NULL DEFAULT 0,
  consent_given TINYINT(1) NOT NULL DEFAULT 0,
  consent_at DATETIME NULL DEFAULT NULL,
  uploaded_by_name VARCHAR(120) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_guest_docs_prop_booking_guest (property_id, booking_id, guest_id),
  CONSTRAINT fk_guest_docs_property FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE,
  CONSTRAINT fk_guest_docs_booking FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
  CONSTRAINT fk_guest_docs_guest FOREIGN KEY (guest_id) REFERENCES reservation_guests(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
