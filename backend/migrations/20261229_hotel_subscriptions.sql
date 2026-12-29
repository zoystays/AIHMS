-- Migration: 20261229_hotel_subscriptions.sql
-- Additive-only migration for Hotel Subscription Management.
-- Do NOT run against production without explicit approval and backup.

CREATE TABLE IF NOT EXISTS hotel_subscriptions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    property_id BIGINT UNSIGNED NOT NULL,
    start_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    status ENUM('active', 'expired', 'inactive', 'suspended') NOT NULL DEFAULT 'active',
    created_by_user_id BIGINT UNSIGNED NULL,
    updated_by_user_id BIGINT UNSIGNED NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_hotel_subscriptions_property_id (property_id),
    KEY idx_hotel_subscriptions_status_expiry (status, expiry_date),
    CONSTRAINT fk_hotel_subscriptions_property
        FOREIGN KEY (property_id) REFERENCES properties (property_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS hotel_subscription_audit_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    subscription_id BIGINT UNSIGNED NOT NULL,
    property_id BIGINT UNSIGNED NOT NULL,
    action VARCHAR(40) NOT NULL,
    previous_expiry_date DATE NULL,
    new_expiry_date DATE NULL,
    previous_status VARCHAR(20) NULL,
    new_status VARCHAR(20) NULL,
    reason VARCHAR(255) NULL,
    changed_by_user_id BIGINT UNSIGNED NULL,
    changed_by_identifier VARCHAR(150) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_hotel_sub_audit_property_created (property_id, created_at),
    KEY idx_hotel_sub_audit_subscription_id (subscription_id),
    CONSTRAINT fk_hotel_sub_audit_subscription
        FOREIGN KEY (subscription_id) REFERENCES hotel_subscriptions (id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
