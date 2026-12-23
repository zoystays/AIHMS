-- Additive migration for unified super_admin_users table
-- Preserves existing users and platform_sub_users records; no UNIQUE on email to allow existing duplicate admin@admin.com

CREATE TABLE IF NOT EXISTS super_admin_users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    legacy_user_id BIGINT UNSIGNED NULL,
    legacy_platform_sub_user_id BIGINT UNSIGNED NULL,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL,
    username VARCHAR(80) NULL,
    phone_number VARCHAR(40) NOT NULL DEFAULT '',
    designation VARCHAR(120) NOT NULL DEFAULT '',
    password_hash VARCHAR(255) NOT NULL,
    password_encrypted TEXT NULL,
    role ENUM('SUPER_ADMIN', 'ADMIN') NOT NULL DEFAULT 'ADMIN',
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    created_by BIGINT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_sau_legacy_user (legacy_user_id),
    UNIQUE KEY uq_sau_legacy_psu (legacy_platform_sub_user_id),
    INDEX idx_sau_email (email),
    INDEX idx_sau_username (username),
    CONSTRAINT fk_sau_created_by FOREIGN KEY (created_by) REFERENCES super_admin_users(id) ON DELETE SET NULL
);

ALTER TABLE auth_sessions
    ADD COLUMN user_source ENUM('users', 'super_admin_users') NOT NULL DEFAULT 'users';

-- Migrate existing SUPER_ADMIN (users.user_id = 5)
INSERT INTO super_admin_users (legacy_user_id, name, email, username, phone_number, designation, password_hash, role, status)
SELECT u.user_id, COALESCE(u.full_name, 'Super Admin'), u.email, u.username, COALESCE(u.phone_number, ''), 'Super Admin', u.password_hash, 'SUPER_ADMIN', COALESCE(u.account_status, 'active')
FROM users u
WHERE u.user_id = 5
  AND NOT EXISTS (SELECT 1 FROM super_admin_users s WHERE s.legacy_user_id = u.user_id);

-- Migrate existing ZOY Admin (users.user_id = 1)
INSERT INTO super_admin_users (legacy_user_id, name, email, username, phone_number, designation, password_hash, role, status)
SELECT u.user_id, COALESCE(u.full_name, 'ZOY Admin'), u.email, u.username, COALESCE(u.phone_number, ''), 'Admin', u.password_hash, 'ADMIN', COALESCE(u.account_status, 'active')
FROM users u
WHERE u.user_id = 1
  AND NOT EXISTS (SELECT 1 FROM super_admin_users s WHERE s.legacy_user_id = u.user_id);

-- Rollback instructions:
-- ALTER TABLE auth_sessions DROP COLUMN user_source;
-- DROP TABLE IF EXISTS super_admin_users;
