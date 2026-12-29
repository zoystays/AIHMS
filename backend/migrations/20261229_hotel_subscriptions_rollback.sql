-- Rollback: 20261229_hotel_subscriptions_rollback.sql
-- Safely drops only the additive hotel subscription tables.

DROP TABLE IF EXISTS hotel_subscription_audit_logs;
DROP TABLE IF EXISTS hotel_subscriptions;
