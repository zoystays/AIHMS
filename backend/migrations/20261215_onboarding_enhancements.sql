-- Additive migration for AIHMS Onboarding Enhancements
-- Safe: adds nullable/defaulted columns only; preserves all existing records.
-- Do NOT run automatically against production without DBA approval.

ALTER TABLE room_types
    ADD COLUMN max_guests INT NOT NULL DEFAULT 2,
    ADD COLUMN included_adults INT NOT NULL DEFAULT 2,
    ADD COLUMN extra_adult_rate INT NOT NULL DEFAULT 0;

ALTER TABLE rate_plans
    ADD COLUMN meal_inclusions TEXT NULL;

ALTER TABLE users
    ADD COLUMN must_change_password TINYINT(1) NOT NULL DEFAULT 0;
