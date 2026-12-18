-- ============================================================================
-- AIHMS Room Blocks - ADDITIVE IDEMPOTENT MIGRATION
-- Target DB: apiaihms_db (MariaDB 10.11+ / MySQL 8.0+)
-- Do NOT execute without explicit authorization.
-- ============================================================================

CREATE TABLE IF NOT EXISTS `room_blocks` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `property_id` BIGINT UNSIGNED NOT NULL,
  `room_type_id` BIGINT UNSIGNED NOT NULL,
  `quantity` INT NOT NULL,
  `start_date` DATE NOT NULL,
  `end_date` DATE NOT NULL,
  `reason` VARCHAR(40) NOT NULL DEFAULT 'Maintenance',
  `notes` VARCHAR(255) NOT NULL DEFAULT '',
  `status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `created_by_user_id` BIGINT UNSIGNED NOT NULL,
  `released_by_user_id` BIGINT UNSIGNED NULL,
  `released_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  INDEX `idx_room_blocks_prop_room_dates` (`property_id`, `room_type_id`, `status`, `start_date`, `end_date`),
  CONSTRAINT `fk_room_blocks_prop` FOREIGN KEY (`property_id`) REFERENCES `properties`(`property_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_room_blocks_room` FOREIGN KEY (`room_type_id`) REFERENCES `room_types`(`room_type_id`) ON DELETE CASCADE,
  CONSTRAINT `fk_room_blocks_creator` FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`user_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_room_blocks_releaser` FOREIGN KEY (`released_by_user_id`) REFERENCES `users`(`user_id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
