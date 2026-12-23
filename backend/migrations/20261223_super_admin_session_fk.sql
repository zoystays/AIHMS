-- Additive migration: allow auth_sessions to reference super_admin_users.id safely
ALTER TABLE auth_sessions
    MODIFY COLUMN user_id BIGINT UNSIGNED NULL,
    ADD COLUMN super_admin_user_id BIGINT UNSIGNED NULL,
    ADD INDEX idx_auth_sessions_sau (super_admin_user_id, revoked_at),
    ADD CONSTRAINT fk_auth_sessions_sau FOREIGN KEY (super_admin_user_id) REFERENCES super_admin_users(id) ON DELETE CASCADE;
