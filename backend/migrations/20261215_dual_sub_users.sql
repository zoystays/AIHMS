-- AIHMS Dual Sub-User Management (Additive Migration)
-- IMPORTANT: Do NOT execute against production without verifying `users` and `properties` PK column names & types:
--   SHOW COLUMNS FROM users LIKE '%id';
--   SHOW COLUMNS FROM properties LIKE '%id';
-- In production MySQL where PKs are `users.user_id` and `properties.property_id` (signed INT):
-- Adjust column names if your local schema uses `users.id` / `properties.id`.

CREATE TABLE IF NOT EXISTS platform_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(80) NOT NULL,
  module VARCHAR(40) NOT NULL,
  action VARCHAR(40) NOT NULL,
  label VARCHAR(120) NOT NULL,
  description VARCHAR(255) NOT NULL DEFAULT '',
  CONSTRAINT uq_platform_permissions_code UNIQUE (code),
  INDEX idx_platform_permissions_module (module)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS platform_roles (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(80) NOT NULL,
  slug VARCHAR(80) NOT NULL,
  description VARCHAR(255) NOT NULL DEFAULT '',
  is_active BOOLEAN NOT NULL DEFAULT 1,
  created_by_user_id BIGINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_platform_roles_slug UNIQUE (slug),
  CONSTRAINT fk_platform_roles_creator FOREIGN KEY (created_by_user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS platform_role_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  role_id INT NOT NULL,
  permission_id INT NOT NULL,
  CONSTRAINT uq_platform_role_perm UNIQUE (role_id, permission_id),
  INDEX idx_platform_rp_role (role_id),
  INDEX idx_platform_rp_perm (permission_id),
  CONSTRAINT fk_platform_rp_role FOREIGN KEY (role_id) REFERENCES platform_roles(id) ON DELETE CASCADE,
  CONSTRAINT fk_platform_rp_perm FOREIGN KEY (permission_id) REFERENCES platform_permissions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS platform_sub_users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  role_id INT NOT NULL,
  created_by_user_id BIGINT UNSIGNED NOT NULL,
  full_name VARCHAR(120) NOT NULL,
  username VARCHAR(80) NOT NULL,
  email VARCHAR(160) NOT NULL,
  phone_number VARCHAR(40) NOT NULL DEFAULT '',
  password_hash VARCHAR(255) NOT NULL,
  account_status VARCHAR(30) NOT NULL DEFAULT 'pending',
  last_login_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_platform_sub_users_username UNIQUE (username),
  CONSTRAINT uq_platform_sub_users_email UNIQUE (email),
  INDEX idx_platform_sub_users_role_status (role_id, account_status),
  CONSTRAINT fk_platform_sub_users_role FOREIGN KEY (role_id) REFERENCES platform_roles(id) ON DELETE RESTRICT,
  CONSTRAINT fk_platform_sub_users_creator FOREIGN KEY (created_by_user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS platform_user_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  sub_user_id INT NOT NULL,
  permission_id INT NOT NULL,
  effect VARCHAR(10) NOT NULL,
  CONSTRAINT uq_platform_user_perm UNIQUE (sub_user_id, permission_id),
  INDEX idx_platform_up_user (sub_user_id),
  INDEX idx_platform_up_perm (permission_id),
  CONSTRAINT fk_platform_up_user FOREIGN KEY (sub_user_id) REFERENCES platform_sub_users(id) ON DELETE CASCADE,
  CONSTRAINT fk_platform_up_perm FOREIGN KEY (permission_id) REFERENCES platform_permissions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS platform_auth_sessions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  jti VARCHAR(64) NOT NULL,
  sub_user_id INT NOT NULL,
  expires_at DATETIME NOT NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_platform_auth_sessions_jti UNIQUE (jti),
  INDEX idx_platform_auth_sessions_user_revoked (sub_user_id, revoked_at),
  CONSTRAINT fk_platform_auth_sessions_user FOREIGN KEY (sub_user_id) REFERENCES platform_sub_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(80) NOT NULL,
  module VARCHAR(40) NOT NULL,
  action VARCHAR(40) NOT NULL,
  label VARCHAR(120) NOT NULL,
  description VARCHAR(255) NOT NULL DEFAULT '',
  CONSTRAINT uq_hotel_permissions_code UNIQUE (code),
  INDEX idx_hotel_permissions_module (module)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_roles (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id BIGINT UNSIGNED NOT NULL,
  name VARCHAR(80) NOT NULL,
  slug VARCHAR(80) NOT NULL,
  description VARCHAR(255) NOT NULL DEFAULT '',
  is_active BOOLEAN NOT NULL DEFAULT 1,
  created_by_user_id BIGINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_hotel_roles_prop_slug UNIQUE (property_id, slug),
  INDEX idx_hotel_roles_prop (property_id),
  CONSTRAINT fk_hotel_roles_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_roles_creator FOREIGN KEY (created_by_user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_role_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  role_id INT NOT NULL,
  permission_id INT NOT NULL,
  CONSTRAINT uq_hotel_role_perm UNIQUE (role_id, permission_id),
  INDEX idx_hotel_rp_role (role_id),
  INDEX idx_hotel_rp_perm (permission_id),
  CONSTRAINT fk_hotel_rp_role FOREIGN KEY (role_id) REFERENCES hotel_roles(id) ON DELETE CASCADE,
  CONSTRAINT fk_hotel_rp_perm FOREIGN KEY (permission_id) REFERENCES hotel_permissions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_sub_users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id BIGINT UNSIGNED NOT NULL,
  role_id INT NOT NULL,
  created_by_user_id BIGINT UNSIGNED NOT NULL,
  full_name VARCHAR(120) NOT NULL,
  username VARCHAR(80) NOT NULL,
  email VARCHAR(160) NOT NULL,
  phone_number VARCHAR(40) NOT NULL DEFAULT '',
  password_hash VARCHAR(255) NOT NULL,
  account_status VARCHAR(30) NOT NULL DEFAULT 'pending',
  last_login_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_hotel_sub_users_id_prop UNIQUE (id, property_id),
  CONSTRAINT uq_hotel_sub_users_username UNIQUE (username),
  CONSTRAINT uq_hotel_sub_users_email UNIQUE (email),
  INDEX idx_hotel_sub_users_prop_status (property_id, account_status),
  CONSTRAINT fk_hotel_sub_users_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_sub_users_role FOREIGN KEY (role_id) REFERENCES hotel_roles(id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_sub_users_creator FOREIGN KEY (created_by_user_id) REFERENCES users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_user_permissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  sub_user_id INT NOT NULL,
  permission_id INT NOT NULL,
  effect VARCHAR(10) NOT NULL,
  CONSTRAINT uq_hotel_user_perm UNIQUE (sub_user_id, permission_id),
  INDEX idx_hotel_up_user (sub_user_id),
  INDEX idx_hotel_up_perm (permission_id),
  CONSTRAINT fk_hotel_up_user FOREIGN KEY (sub_user_id) REFERENCES hotel_sub_users(id) ON DELETE CASCADE,
  CONSTRAINT fk_hotel_up_perm FOREIGN KEY (permission_id) REFERENCES hotel_permissions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_auth_sessions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  jti VARCHAR(64) NOT NULL,
  sub_user_id INT NOT NULL,
  property_id BIGINT UNSIGNED NOT NULL,
  expires_at DATETIME NOT NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_hotel_auth_sessions_jti UNIQUE (jti),
  INDEX idx_hotel_auth_sessions_user_revoked (sub_user_id, revoked_at),
  CONSTRAINT fk_hotel_auth_sessions_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE RESTRICT,
  CONSTRAINT fk_hotel_auth_sessions_user_prop FOREIGN KEY (sub_user_id, property_id) REFERENCES hotel_sub_users(id, property_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS sub_user_audit_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  system_scope VARCHAR(20) NOT NULL,
  property_id BIGINT UNSIGNED NULL,
  actor_type VARCHAR(30) NOT NULL,
  actor_id INT NOT NULL,
  actor_identifier VARCHAR(160) NOT NULL DEFAULT '',
  action VARCHAR(80) NOT NULL,
  target_type VARCHAR(40) NOT NULL DEFAULT '',
  target_id INT NULL,
  details_json JSON NOT NULL,
  ip_address VARCHAR(64) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_sub_user_audit_scope_prop_time (system_scope, property_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
