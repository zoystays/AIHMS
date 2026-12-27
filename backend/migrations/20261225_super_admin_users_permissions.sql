-- Additive migration: add nullable permissions_json column to super_admin_users
ALTER TABLE super_admin_users
  ADD COLUMN permissions_json TEXT NULL DEFAULT NULL;
