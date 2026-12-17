-- ============================================================================
-- AIHMS Multi-Property Hotel Ownership - ADDITIVE IDEMPOTENT MIGRATION
-- Target DB: apiaihms_db (MariaDB 10.11+ / MySQL 8.0+)
--
-- SAFETY RULES:
-- 1. Existing properties default to approval_status = 'approved' so live
--    properties (including Property 101 and AIHMS DEMO PROPERTY) remain active.
-- 2. All FKs to users.user_id and properties.property_id use BIGINT UNSIGNED
--    and ON DELETE RESTRICT.
-- 3. Backfill inserts into hotel_ownerships are idempotent (INSERT IGNORE).
-- 4. Do NOT execute without explicit authorization.
-- ============================================================================

DELIMITER $$

DROP PROCEDURE IF EXISTS sp_aihms_mp_add_col_if_missing $$
CREATE PROCEDURE sp_aihms_mp_add_col_if_missing(
  IN p_table VARCHAR(64),
  IN p_column VARCHAR(64),
  IN p_definition TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND COLUMN_NAME = p_column
  ) THEN
    SET @sql = CONCAT('ALTER TABLE `', p_table, '` ADD COLUMN `', p_column, '` ', p_definition);
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END $$

DROP PROCEDURE IF EXISTS sp_aihms_mp_add_idx_if_missing $$
CREATE PROCEDURE sp_aihms_mp_add_idx_if_missing(
  IN p_table VARCHAR(64),
  IN p_index VARCHAR(64),
  IN p_definition TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND INDEX_NAME = p_index
  ) THEN
    SET @sql = CONCAT('ALTER TABLE `', p_table, '` ADD ', p_definition);
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END $$

DELIMITER ;

-- 1. Per-property independent approval status ('pending', 'approved', 'rejected')
CALL sp_aihms_mp_add_col_if_missing(
  'properties',
  'approval_status',
  "VARCHAR(20) NOT NULL DEFAULT 'approved'"
);
CALL sp_aihms_mp_add_idx_if_missing(
  'properties',
  'idx_properties_approval_status',
  'INDEX `idx_properties_approval_status` (`approval_status`)'
);

-- 2. Authoritative multi-property ownership table (reuses Option A schema)
CREATE TABLE IF NOT EXISTS `hotel_ownerships` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `property_id` BIGINT UNSIGNED NOT NULL,
  `is_primary` TINYINT(1) NOT NULL DEFAULT 0,
  `status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `created_by_user_id` BIGINT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_hotel_ownerships_user_prop` (`user_id`, `property_id`),
  KEY `idx_hotel_ownerships_prop` (`property_id`),
  KEY `idx_hotel_ownerships_user_status` (`user_id`, `status`),
  CONSTRAINT `fk_hotel_ownerships_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`user_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_hotel_ownerships_prop` FOREIGN KEY (`property_id`) REFERENCES `properties`(`property_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_hotel_ownerships_created_by` FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`user_id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Idempotent backfill for existing HOTEL_OWNER accounts
INSERT IGNORE INTO `hotel_ownerships` (`user_id`, `property_id`, `is_primary`, `status`, `created_by_user_id`)
SELECT u.`user_id`, u.`property_id`, 1, 'active', u.`user_id`
FROM `users` u
INNER JOIN `properties` p ON p.`property_id` = u.`property_id`
WHERE UPPER(u.`role`) IN ('HOTEL_OWNER', 'PROPERTY_OWNER')
  AND u.`property_id` IS NOT NULL;

INSERT IGNORE INTO `hotel_ownerships` (`user_id`, `property_id`, `is_primary`, `status`, `created_by_user_id`)
SELECT p.`owner_id`, p.`property_id`, 0, 'active', p.`owner_id`
FROM `properties` p
INNER JOIN `users` u ON u.`user_id` = p.`owner_id`
WHERE UPPER(u.`role`) IN ('HOTEL_OWNER', 'PROPERTY_OWNER');

DROP PROCEDURE IF EXISTS sp_aihms_mp_add_col_if_missing;
DROP PROCEDURE IF EXISTS sp_aihms_mp_add_idx_if_missing;
