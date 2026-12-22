-- ============================================================================
-- AIHMS Booking Engine CMS - ADDITIVE IDEMPOTENT MIGRATION
-- Target DB: apiaihms_db (MariaDB 10.11+ / MySQL 8.0+)
-- Do NOT execute without explicit authorization.
-- ============================================================================

CREATE TABLE IF NOT EXISTS `booking_engine_settings` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `property_id` BIGINT UNSIGNED NOT NULL,
  `hotel_name_override` VARCHAR(160) NOT NULL DEFAULT '',
  `tagline` VARCHAR(200) NOT NULL DEFAULT '',
  `description` TEXT NOT NULL,
  `about_text` TEXT NOT NULL,
  `logo_url` VARCHAR(500) NOT NULL DEFAULT '',
  `banner_image_url` VARCHAR(500) NOT NULL DEFAULT '',
  `banner_title` VARCHAR(200) NOT NULL DEFAULT '',
  `banner_subtitle` VARCHAR(300) NOT NULL DEFAULT '',
  `banner_cta_text` VARCHAR(80) NOT NULL DEFAULT 'Book Now',
  `gallery_json` JSON NULL,
  `amenities_json` JSON NULL,
  `room_content_json` JSON NULL,
  `contact_phone` VARCHAR(60) NOT NULL DEFAULT '',
  `contact_email` VARCHAR(160) NOT NULL DEFAULT '',
  `address_override` VARCHAR(300) NOT NULL DEFAULT '',
  `location_notes` VARCHAR(300) NOT NULL DEFAULT '',
  `check_in_time` VARCHAR(40) NOT NULL DEFAULT '2:00 PM',
  `check_out_time` VARCHAR(40) NOT NULL DEFAULT '12:00 PM',
  `cancellation_policy` TEXT NOT NULL,
  `hotel_policies` TEXT NOT NULL,
  `theme_color` VARCHAR(20) NOT NULL DEFAULT '#b4882b',
  `is_published` TINYINT(1) NOT NULL DEFAULT 1,
  `updated_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_booking_engine_settings_property` (`property_id`),
  CONSTRAINT `fk_be_settings_property` FOREIGN KEY (`property_id`) REFERENCES `properties`(`property_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_be_settings_user` FOREIGN KEY (`updated_by_user_id`) REFERENCES `users`(`user_id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
