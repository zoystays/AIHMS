-- ============================================================================
-- AIHMS Option A Central Users Consolidation - PHASED ADDITIVE MIGRATION
-- Target DB: apiaihms_db (MariaDB 10.11+)
--
-- SAFETY RULES:
-- 1. DO NOT run until 20261216_option_a_preflight.sql passes with ZERO unresolved
--    collisions and a verified full backup of apiaihms_db exists.
-- 2. All FKs to users.user_id and properties.property_id use BIGINT UNSIGNED
--    and ON DELETE RESTRICT for ownership/business/permission integrity.
-- 3. Legacy sub-user tables (platform_sub_users, hotel_sub_users, etc.) are
--    RETAINED untouched for safe rollback.
-- 4. Existing core users.role values are preserved in users.legacy_role before
--    normalization to SUPER_ADMIN, ADMIN, HOTEL_OWNER, HOTEL_ADMIN_USER, HOTEL_USER.
-- 5. Any existing users.role = 'admin' rows are NOT normalized automatically;
--    review and map explicitly after preflight inspection.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- PHASE A: Idempotent Additive DDL (INFORMATION_SCHEMA guarded)
-- ----------------------------------------------------------------------------

DELIMITER $$

DROP PROCEDURE IF EXISTS sp_aihms_add_col_if_missing $$
CREATE PROCEDURE sp_aihms_add_col_if_missing(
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

DROP PROCEDURE IF EXISTS sp_aihms_add_idx_if_missing $$
CREATE PROCEDURE sp_aihms_add_idx_if_missing(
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

DROP PROCEDURE IF EXISTS sp_aihms_add_fk_if_missing $$
CREATE PROCEDURE sp_aihms_add_fk_if_missing(
  IN p_table VARCHAR(64),
  IN p_fk_name VARCHAR(64),
  IN p_definition TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table
      AND CONSTRAINT_NAME = p_fk_name AND CONSTRAINT_TYPE = 'FOREIGN KEY'
  ) THEN
    SET @sql = CONCAT('ALTER TABLE `', p_table, '` ADD CONSTRAINT `', p_fk_name, '` ', p_definition);
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END $$

DELIMITER ;

-- Additive columns on central users table
CALL sp_aihms_add_col_if_missing('users', 'must_change_password', 'TINYINT(1) NOT NULL DEFAULT 0');
CALL sp_aihms_add_col_if_missing('users', 'legacy_role', 'VARCHAR(30) NULL');
CALL sp_aihms_add_col_if_missing('users', 'needs_property_assignment', 'TINYINT(1) NOT NULL DEFAULT 0');
CALL sp_aihms_add_col_if_missing('users', 'platform_role_id', 'INT NULL');
CALL sp_aihms_add_col_if_missing('users', 'hotel_role_id', 'INT NULL');
CALL sp_aihms_add_col_if_missing('users', 'created_by_user_id', 'BIGINT UNSIGNED NULL');
CALL sp_aihms_add_col_if_missing('users', 'last_login_at', 'DATETIME NULL');
CALL sp_aihms_add_col_if_missing('users', 'legacy_source_table', 'VARCHAR(32) NULL');
CALL sp_aihms_add_col_if_missing('users', 'legacy_source_id', 'BIGINT UNSIGNED NULL');

CALL sp_aihms_add_idx_if_missing('users', 'uq_users_legacy_source', 'CONSTRAINT `uq_users_legacy_source` UNIQUE (`legacy_source_table`, `legacy_source_id`)');
CALL sp_aihms_add_idx_if_missing('users', 'idx_users_role_status', 'INDEX `idx_users_role_status` (`role`, `account_status`)');
CALL sp_aihms_add_idx_if_missing('users', 'idx_users_platform_role', 'INDEX `idx_users_platform_role` (`platform_role_id`)');
CALL sp_aihms_add_idx_if_missing('users', 'idx_users_hotel_role', 'INDEX `idx_users_hotel_role` (`hotel_role_id`)');

CALL sp_aihms_add_fk_if_missing('users', 'fk_users_platform_role', 'FOREIGN KEY (`platform_role_id`) REFERENCES `platform_roles`(`id`) ON DELETE RESTRICT');
CALL sp_aihms_add_fk_if_missing('users', 'fk_users_hotel_role', 'FOREIGN KEY (`hotel_role_id`) REFERENCES `hotel_roles`(`id`) ON DELETE RESTRICT');
CALL sp_aihms_add_fk_if_missing('users', 'fk_users_created_by', 'FOREIGN KEY (`created_by_user_id`) REFERENCES `users`(`user_id`) ON DELETE RESTRICT');

-- Authoritative multi-hotel ownership table (ON DELETE RESTRICT)
CREATE TABLE IF NOT EXISTS hotel_ownerships (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT UNSIGNED NOT NULL,
  property_id BIGINT UNSIGNED NOT NULL,
  is_primary TINYINT(1) NOT NULL DEFAULT 0,
  status VARCHAR(20) NOT NULL DEFAULT 'active',
  created_by_user_id BIGINT UNSIGNED NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_hotel_ownerships_user_prop UNIQUE (user_id, property_id),
  INDEX idx_hotel_ownerships_prop (property_id),
  INDEX idx_hotel_ownerships_user_status (user_id, status),
  CONSTRAINT fk_hotel_ownerships_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_ownerships_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_ownerships_creator FOREIGN KEY (created_by_user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Unified per-user permission overrides (ON DELETE RESTRICT on user_id)
CREATE TABLE IF NOT EXISTS user_permission_overrides (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT UNSIGNED NOT NULL,
  system_scope VARCHAR(20) NOT NULL, -- 'platform' | 'hotel'
  permission_code VARCHAR(80) NOT NULL,
  effect VARCHAR(10) NOT NULL, -- 'grant' | 'revoke'
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_user_perm_override UNIQUE (user_id, system_scope, permission_code),
  INDEX idx_user_perm_override_user (user_id),
  CONSTRAINT fk_user_perm_override_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Extend auth_sessions for isolated session scopes without merging cookies
CALL sp_aihms_add_col_if_missing('auth_sessions', 'session_scope', "VARCHAR(30) NOT NULL DEFAULT 'core'");
CALL sp_aihms_add_col_if_missing('auth_sessions', 'property_id', 'BIGINT UNSIGNED NULL');
CALL sp_aihms_add_idx_if_missing('auth_sessions', 'idx_auth_sessions_scope', 'INDEX `idx_auth_sessions_scope` (`session_scope`, `revoked_at`)');
CALL sp_aihms_add_fk_if_missing('auth_sessions', 'fk_auth_sessions_prop', 'FOREIGN KEY (`property_id`) REFERENCES `properties`(`property_id`) ON DELETE RESTRICT');

DROP PROCEDURE IF EXISTS sp_aihms_add_col_if_missing;
DROP PROCEDURE IF EXISTS sp_aihms_add_idx_if_missing;
DROP PROCEDURE IF EXISTS sp_aihms_add_fk_if_missing;

-- ----------------------------------------------------------------------------
-- PHASE B: Preserve legacy_role, Flag Invalid Staff Properties, Normalize Roles
-- ----------------------------------------------------------------------------

-- Preserve original role and source before any update
UPDATE users
SET
  legacy_role = COALESCE(legacy_role, role),
  legacy_source_table = COALESCE(legacy_source_table, 'users')
WHERE legacy_source_table IS NULL OR legacy_source_table = 'users';

-- Flag existing staff/hotel_admin with NULL or nonexistent property_id
UPDATE users u
LEFT JOIN properties p ON p.property_id = u.property_id
SET
  u.property_id = NULL,
  u.needs_property_assignment = 1
WHERE u.legacy_source_table = 'users'
  AND u.role IN ('staff', 'hotel_admin', 'HOTEL_USER', 'HOTEL_ADMIN_USER')
  AND (u.property_id IS NULL OR p.property_id IS NULL);

-- Normalize core roles (explicitly excludes 'admin' unless reviewed separately)
UPDATE users
SET role = CASE role
  WHEN 'super_admin' THEN 'SUPER_ADMIN'
  WHEN 'hotel_owner' THEN 'HOTEL_OWNER'
  WHEN 'hotel_admin' THEN 'HOTEL_ADMIN_USER'
  WHEN 'staff' THEN 'HOTEL_USER'
  ELSE role
END
WHERE legacy_source_table = 'users'
  AND role IN ('super_admin', 'hotel_owner', 'hotel_admin', 'staff');

-- Backfill hotel_ownerships from verified HOTEL_OWNER -> users.property_id
INSERT IGNORE INTO hotel_ownerships (user_id, property_id, is_primary, status)
SELECT u.user_id, u.property_id, 1, 'active'
FROM users u
INNER JOIN properties p ON p.property_id = u.property_id
WHERE u.role = 'HOTEL_OWNER'
  AND u.property_id IS NOT NULL;

-- Backfill hotel_ownerships from verified properties.owner_id -> HOTEL_OWNER user
INSERT IGNORE INTO hotel_ownerships (user_id, property_id, is_primary, status)
SELECT u.user_id, p.property_id, 0, 'active'
FROM properties p
INNER JOIN users u ON u.user_id = p.owner_id
WHERE u.role = 'HOTEL_OWNER';

-- ----------------------------------------------------------------------------
-- PHASE C: Collision-Safe Migration of platform_sub_users & hotel_sub_users
-- ----------------------------------------------------------------------------

-- Migrate non-colliding platform_sub_users -> users (role = 'ADMIN')
INSERT INTO users (
  property_id,
  full_name,
  username,
  email,
  phone_number,
  password_hash,
  role,
  legacy_role,
  permissions_json,
  account_status,
  must_change_password,
  needs_property_assignment,
  platform_role_id,
  created_by_user_id,
  last_login_at,
  legacy_source_table,
  legacy_source_id,
  created_at,
  updated_at
)
SELECT
  NULL,
  psu.full_name,
  psu.username,
  psu.email,
  psu.phone_number,
  psu.password_hash,
  'ADMIN',
  'platform_sub_user',
  NULL,
  psu.account_status,
  0,
  0,
  psu.role_id,
  psu.created_by_user_id,
  psu.last_login_at,
  'platform_sub_users',
  psu.id,
  psu.created_at,
  psu.updated_at
FROM platform_sub_users psu
WHERE NOT EXISTS (
  SELECT 1 FROM users u
  WHERE u.legacy_source_table = 'platform_sub_users' AND u.legacy_source_id = psu.id
)
AND NOT EXISTS (
  SELECT 1 FROM users u
  WHERE LOWER(u.email) = LOWER(psu.email) OR LOWER(u.username) = LOWER(psu.username)
);

-- Migrate non-colliding hotel_sub_users -> users (role = 'HOTEL_USER')
INSERT INTO users (
  property_id,
  full_name,
  username,
  email,
  phone_number,
  password_hash,
  role,
  legacy_role,
  permissions_json,
  account_status,
  must_change_password,
  needs_property_assignment,
  hotel_role_id,
  created_by_user_id,
  last_login_at,
  legacy_source_table,
  legacy_source_id,
  created_at,
  updated_at
)
SELECT
  hsu.property_id,
  hsu.full_name,
  hsu.username,
  hsu.email,
  hsu.phone_number,
  hsu.password_hash,
  'HOTEL_USER',
  'hotel_sub_user',
  NULL,
  hsu.account_status,
  0,
  0,
  hsu.role_id,
  hsu.created_by_user_id,
  hsu.last_login_at,
  'hotel_sub_users',
  hsu.id,
  hsu.created_at,
  hsu.updated_at
FROM hotel_sub_users hsu
WHERE NOT EXISTS (
  SELECT 1 FROM users u
  WHERE u.legacy_source_table = 'hotel_sub_users' AND u.legacy_source_id = hsu.id
)
AND NOT EXISTS (
  SELECT 1 FROM users u
  WHERE LOWER(u.email) = LOWER(hsu.email) OR LOWER(u.username) = LOWER(hsu.username)
);

-- Migrate platform_user_permissions -> user_permission_overrides
INSERT IGNORE INTO user_permission_overrides (user_id, system_scope, permission_code, effect)
SELECT
  u.user_id,
  'platform',
  pp.code,
  pup.effect
FROM platform_user_permissions pup
INNER JOIN platform_permissions pp ON pp.id = pup.permission_id
INNER JOIN users u ON u.legacy_source_table = 'platform_sub_users' AND u.legacy_source_id = pup.sub_user_id;

-- Migrate hotel_user_permissions -> user_permission_overrides
INSERT IGNORE INTO user_permission_overrides (user_id, system_scope, permission_code, effect)
SELECT
  u.user_id,
  'hotel',
  hp.code,
  hup.effect
FROM hotel_user_permissions hup
INNER JOIN hotel_permissions hp ON hp.id = hup.permission_id
INNER JOIN users u ON u.legacy_source_table = 'hotel_sub_users' AND u.legacy_source_id = hup.sub_user_id;

-- Migrate active unexpired platform_auth_sessions -> auth_sessions
INSERT IGNORE INTO auth_sessions (jti, user_id, session_scope, property_id, expires_at, revoked_at, created_at)
SELECT
  pas.jti,
  u.user_id,
  'platform_sub_user',
  NULL,
  pas.expires_at,
  pas.revoked_at,
  pas.created_at
FROM platform_auth_sessions pas
INNER JOIN users u ON u.legacy_source_table = 'platform_sub_users' AND u.legacy_source_id = pas.sub_user_id
WHERE pas.revoked_at IS NULL AND pas.expires_at > UTC_TIMESTAMP();

-- Migrate active unexpired hotel_auth_sessions -> auth_sessions
INSERT IGNORE INTO auth_sessions (jti, user_id, session_scope, property_id, expires_at, revoked_at, created_at)
SELECT
  has.jti,
  u.user_id,
  'hotel_sub_user',
  has.property_id,
  has.expires_at,
  has.revoked_at,
  has.created_at
FROM hotel_auth_sessions has
INNER JOIN users u ON u.legacy_source_table = 'hotel_sub_users' AND u.legacy_source_id = has.sub_user_id
WHERE has.revoked_at IS NULL AND has.expires_at > UTC_TIMESTAMP();
