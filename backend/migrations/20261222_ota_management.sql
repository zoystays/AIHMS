-- Additive migration for Hotel Owner OTA Management
-- Creates ota_credentials, ota_room_mappings, and ota_rate_plan_mappings

CREATE TABLE IF NOT EXISTS ota_credentials (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    property_id BIGINT UNSIGNED NOT NULL,
    channel_name VARCHAR(100) NOT NULL,
    hotel_id_code VARCHAR(100) NOT NULL,
    username VARCHAR(160) NOT NULL,
    password_encrypted TEXT NOT NULL,
    portal_url VARCHAR(500) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_ota_cred_property (property_id),
    CONSTRAINT fk_ota_cred_property FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ota_room_mappings (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    property_id BIGINT UNSIGNED NOT NULL,
    room_type_id BIGINT UNSIGNED NOT NULL,
    channel_name VARCHAR(100) NOT NULL,
    ota_room_id VARCHAR(120) NOT NULL DEFAULT '',
    ota_room_name VARCHAR(160) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_ota_room_map (property_id, room_type_id, channel_name),
    INDEX idx_ota_room_map_prop (property_id),
    CONSTRAINT fk_ota_room_map_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE,
    CONSTRAINT fk_ota_room_map_rt FOREIGN KEY (room_type_id) REFERENCES room_types(room_type_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ota_rate_plan_mappings (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    property_id BIGINT UNSIGNED NOT NULL,
    rate_plan_id BIGINT UNSIGNED NOT NULL,
    channel_name VARCHAR(100) NOT NULL,
    ota_rate_plan_id VARCHAR(120) NOT NULL DEFAULT '',
    ota_rate_plan_name VARCHAR(160) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_ota_rp_map (property_id, rate_plan_id, channel_name),
    INDEX idx_ota_rp_map_prop (property_id),
    CONSTRAINT fk_ota_rp_map_prop FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE,
    CONSTRAINT fk_ota_rp_map_rp FOREIGN KEY (rate_plan_id) REFERENCES rate_plans(rate_plan_id) ON DELETE CASCADE
);
