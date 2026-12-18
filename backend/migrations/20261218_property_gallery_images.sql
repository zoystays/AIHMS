-- Migration: Add property_gallery_images table for per-property hotel gallery images
-- Date: 2026-12-18

CREATE TABLE IF NOT EXISTS property_gallery_images (
    id INT AUTO_INCREMENT PRIMARY KEY,
    property_id BIGINT UNSIGNED NOT NULL,
    image_url VARCHAR(512) NOT NULL,
    public_id VARCHAR(255) NULL,
    title VARCHAR(150) NULL,
    sort_order INT NOT NULL DEFAULT 0,
    is_primary TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_property_gallery_property_order (property_id, sort_order),
    CONSTRAINT fk_property_gallery_property
        FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE
);
