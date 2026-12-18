-- Migration: Add property_addons and booking_addons tables for dynamic property-wise add-ons
-- Date: 2026-12-18

CREATE TABLE IF NOT EXISTS property_addons (
    id INT AUTO_INCREMENT PRIMARY KEY,
    property_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(120) NOT NULL,
    description VARCHAR(500) NULL,
    price DECIMAL(10, 2) NOT NULL,
    pricing_type VARCHAR(30) NOT NULL DEFAULT 'fixed',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_property_addons_property_active (property_id, is_active),
    CONSTRAINT fk_property_addons_property
        FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS booking_addons (
    id INT AUTO_INCREMENT PRIMARY KEY,
    booking_id INT NOT NULL,
    addon_id INT NOT NULL,
    name VARCHAR(120) NOT NULL,
    pricing_type VARCHAR(30) NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    quantity INT NOT NULL DEFAULT 1,
    total_price DECIMAL(10, 2) NOT NULL,
    INDEX idx_booking_addons_booking (booking_id),
    CONSTRAINT fk_booking_addons_booking
        FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
    CONSTRAINT fk_booking_addons_addon
        FOREIGN KEY (addon_id) REFERENCES property_addons(id) ON DELETE RESTRICT
);
