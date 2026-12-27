-- Additive migration: add session_scope column to auth_sessions
ALTER TABLE auth_sessions
  ADD COLUMN session_scope VARCHAR(30) NOT NULL DEFAULT 'core';
