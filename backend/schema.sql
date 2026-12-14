CREATE DATABASE IF NOT EXISTS aihms_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE aihms_db;

CREATE TABLE IF NOT EXISTS properties (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  slug VARCHAR(180) NOT NULL DEFAULT '',
  property_type VARCHAR(40) NOT NULL DEFAULT 'hotel',
  category VARCHAR(60) NOT NULL DEFAULT 'Hotel',
  onboarding_status VARCHAR(20) NOT NULL DEFAULT 'completed',
  city VARCHAR(80) NOT NULL,
  user_initial VARCHAR(2) NOT NULL DEFAULT 'H',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE INDEX uq_properties_slug (slug)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS room_types (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NOT NULL,
  code VARCHAR(50) NOT NULL,
  name VARCHAR(100) NOT NULL,
  total_rooms INT NOT NULL,
  sort_order INT NOT NULL DEFAULT 0,
  CONSTRAINT fk_room_types_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE,
  CONSTRAINT uq_room_types_property_code UNIQUE (property_id, code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS rate_plans (
  id INT AUTO_INCREMENT PRIMARY KEY,
  room_type_id INT NOT NULL,
  code VARCHAR(50) NOT NULL,
  label VARCHAR(120) NOT NULL,
  base_rate INT NOT NULL,
  is_bold TINYINT(1) NOT NULL DEFAULT 0,
  sort_order INT NOT NULL DEFAULT 0,
  CONSTRAINT fk_rate_plans_room_type
    FOREIGN KEY (room_type_id) REFERENCES room_types(id) ON DELETE CASCADE,
  CONSTRAINT uq_rate_plans_room_code UNIQUE (room_type_id, code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS daily_inventory (
  id INT AUTO_INCREMENT PRIMARY KEY,
  room_type_id INT NOT NULL,
  stay_date DATE NOT NULL,
  available_rooms INT NOT NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_daily_inventory_room_type
    FOREIGN KEY (room_type_id) REFERENCES room_types(id) ON DELETE CASCADE,
  CONSTRAINT uq_daily_inventory_room_date UNIQUE (room_type_id, stay_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS daily_rates (
  id INT AUTO_INCREMENT PRIMARY KEY,
  rate_plan_id INT NOT NULL,
  stay_date DATE NOT NULL,
  rate INT NOT NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_daily_rates_rate_plan
    FOREIGN KEY (rate_plan_id) REFERENCES rate_plans(id) ON DELETE CASCADE,
  CONSTRAINT uq_daily_rates_plan_date UNIQUE (rate_plan_id, stay_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS daily_restrictions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  rate_plan_id INT NOT NULL,
  stay_date DATE NOT NULL,
  stop_sell TINYINT(1) NOT NULL DEFAULT 0,
  min_stay INT NULL,
  max_stay INT NULL,
  closed_to_arrival TINYINT(1) NOT NULL DEFAULT 0,
  closed_to_departure TINYINT(1) NOT NULL DEFAULT 0,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_daily_restrictions_rate_plan
    FOREIGN KEY (rate_plan_id) REFERENCES rate_plans(id) ON DELETE CASCADE,
  CONSTRAINT uq_daily_restrictions_plan_date UNIQUE (rate_plan_id, stay_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS rate_publish_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NOT NULL,
  updated_count INT NOT NULL,
  payload_json JSON NOT NULL,
  published_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_rate_publish_logs_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NOT NULL,
  room_type_id INT NOT NULL,
  rate_plan_id INT NOT NULL,
  booking_id VARCHAR(64) NOT NULL,
  channel VARCHAR(60) NOT NULL,
  business_segment VARCHAR(60) NOT NULL DEFAULT 'Direct',
  customer_name VARCHAR(120) NOT NULL,
  customer_email VARCHAR(160) NOT NULL DEFAULT '',
  customer_phone VARCHAR(40) NOT NULL DEFAULT '',
  payment_mode VARCHAR(30) NOT NULL DEFAULT 'Postpaid',
  state VARCHAR(20) NOT NULL DEFAULT 'new',
  booked_on DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  checkin_date DATE NOT NULL,
  checkout_date DATE NOT NULL,
  num_room_nights INT NOT NULL,
  num_rooms INT NOT NULL DEFAULT 1,
  pax INT NOT NULL DEFAULT 1,
  meal_plan VARCHAR(20) NOT NULL DEFAULT 'CP',
  occupancy_code VARCHAR(20) NOT NULL DEFAULT 'S',
  total_price DECIMAL(10, 2) NOT NULL,
  amount_before_tax DECIMAL(10, 2) NOT NULL,
  tax DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  amount_after_tax DECIMAL(10, 2) NOT NULL,
  commission DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  commission_pct DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
  net_before_tax DECIMAL(10, 2) NOT NULL,
  net_after_tax DECIMAL(10, 2) NOT NULL,
  tds DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  tcs DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  to_be_paid_by_customer DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  ota_to_pay_hotel DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  hotel_to_pay_ota DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  extra_charges DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  booked_by VARCHAR(100) NULL,
  address_line1 VARCHAR(200) NULL,
  city VARCHAR(80) NULL,
  state_name VARCHAR(80) NULL,
  country VARCHAR(80) NULL,
  zip_code VARCHAR(20) NULL,
  discount_pct DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
  partial_payment_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  partial_payment_mode VARCHAR(40) NULL,
  partial_payment_company VARCHAR(120) NULL,
  partial_payment_comments VARCHAR(255) NULL,
  expiration_mins INT NULL,
  special_requests TEXT NULL,
  payment_status VARCHAR(30) NOT NULL DEFAULT 'unpaid',
  is_tentative TINYINT(1) NOT NULL DEFAULT 0,
  tentative_expires_at DATETIME NULL,
  inventory_deducted TINYINT(1) NOT NULL DEFAULT 0,
  inventory_restored TINYINT(1) NOT NULL DEFAULT 0,
  CONSTRAINT uq_bookings_booking_id UNIQUE (booking_id),
  CONSTRAINT fk_bookings_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE,
  CONSTRAINT fk_bookings_room_type
    FOREIGN KEY (room_type_id) REFERENCES room_types(id) ON DELETE RESTRICT,
  CONSTRAINT fk_bookings_rate_plan
    FOREIGN KEY (rate_plan_id) REFERENCES rate_plans(id) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS hotel_settings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NOT NULL,
  address TEXT NOT NULL,
  state VARCHAR(80) NOT NULL DEFAULT '',
  country_code VARCHAR(10) NOT NULL DEFAULT 'IN',
  pin_code VARCHAR(20) NOT NULL DEFAULT '',
  google_map_location VARCHAR(255) NOT NULL DEFAULT '',
  currency VARCHAR(10) NOT NULL DEFAULT 'INR',
  timezone VARCHAR(60) NOT NULL DEFAULT 'Asia/Kolkata',
  latitude VARCHAR(40) NOT NULL DEFAULT '',
  longitude VARCHAR(40) NOT NULL DEFAULT '',
  phone VARCHAR(40) NOT NULL DEFAULT '',
  email VARCHAR(160) NOT NULL DEFAULT '',
  website VARCHAR(255) NOT NULL DEFAULT '',
  google_review_link VARCHAR(255) NOT NULL DEFAULT '',
  bank_name VARCHAR(120) NOT NULL DEFAULT '',
  account_name VARCHAR(120) NOT NULL DEFAULT '',
  account_no VARCHAR(60) NOT NULL DEFAULT '',
  ifsc_code VARCHAR(30) NOT NULL DEFAULT '',
  show_ota_breakup TINYINT(1) NOT NULL DEFAULT 1,
  delink_base_rate TINYINT(1) NOT NULL DEFAULT 0,
  whatsapp_connected TINYINT(1) NOT NULL DEFAULT 0,
  CONSTRAINT uq_hotel_settings_property UNIQUE (property_id),
  CONSTRAINT fk_hotel_settings_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS rate_plan_configs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  rate_plan_id INT NOT NULL,
  colour_code VARCHAR(40) NOT NULL DEFAULT '',
  num_meals INT NOT NULL DEFAULT 1,
  increment_amt INT NOT NULL DEFAULT 0,
  ratio DECIMAL(6, 2) NOT NULL DEFAULT 1.00,
  is_selected TINYINT(1) NOT NULL DEFAULT 1,
  CONSTRAINT uq_rate_plan_configs_plan UNIQUE (rate_plan_id),
  CONSTRAINT fk_rate_plan_configs_plan
    FOREIGN KEY (rate_plan_id) REFERENCES rate_plans(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_accounts (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NOT NULL,
  username VARCHAR(80) NOT NULL DEFAULT 'demo_aihms',
  password_hash VARCHAR(255) NOT NULL DEFAULT '',
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_user_accounts_property UNIQUE (property_id),
  CONSTRAINT fk_user_accounts_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  property_id INT NULL,
  full_name VARCHAR(120) NOT NULL,
  username VARCHAR(80) NOT NULL,
  email VARCHAR(160) NOT NULL,
  phone_number VARCHAR(40) NOT NULL DEFAULT '',
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(30) NOT NULL DEFAULT 'staff',
  permissions_json JSON NULL,
  account_status VARCHAR(30) NOT NULL DEFAULT 'pending',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT uq_users_username UNIQUE (username),
  CONSTRAINT uq_users_email UNIQUE (email),
  INDEX idx_users_role_status (role, account_status),
  CONSTRAINT fk_users_property
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS auth_sessions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  jti VARCHAR(64) NOT NULL,
  user_id INT NOT NULL,
  expires_at DATETIME NOT NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_auth_sessions_jti UNIQUE (jti),
  INDEX idx_auth_sessions_user (user_id),
  CONSTRAINT fk_auth_sessions_user
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS password_reset_tokens (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  token_hash VARCHAR(128) NOT NULL,
  expires_at DATETIME NOT NULL,
  used_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_password_reset_token_hash UNIQUE (token_hash),
  INDEX idx_password_reset_user (user_id),
  CONSTRAINT fk_password_reset_user
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS onboarding_invitations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  token_hash VARCHAR(128) NOT NULL,
  created_by_user_id BIGINT UNSIGNED NOT NULL,
  property_id BIGINT UNSIGNED NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  expires_at DATETIME NOT NULL,
  used_at DATETIME NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_onboarding_invitations_token_hash UNIQUE (token_hash),
  INDEX idx_onboarding_invitations_status (status),
  INDEX idx_onboarding_invitations_user (created_by_user_id),
  INDEX idx_onboarding_invitations_property (property_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
