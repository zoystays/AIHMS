-- ============================================================================
-- AIHMS Option A Central Users Consolidation - SAFE ROLLBACK & RECONCILIATION
--
-- RULES:
-- 1. NEVER delete original core users (legacy_source_table = 'users').
-- 2. Restore original core user roles from users.legacy_role.
-- 3. Before removing migrated sub-user rows from users, audit any accounts
--    created AFTER cutover (legacy_source_table IS NULL) so no data is lost.
-- 4. Legacy platform_sub_users, hotel_sub_users, permissions, sessions, and
--    sub_user_audit_logs remain 100% intact.
-- ============================================================================

-- STEP 1 (READ-ONLY AUDIT): Check for any accounts created after cutover
SELECT user_id, username, email, role, property_id, account_status, created_at
FROM users
WHERE legacy_source_table IS NULL;

-- STEP 2: Restore original lowercase roles on core users without deleting any row
UPDATE users
SET role = legacy_role
WHERE legacy_source_table = 'users'
  AND legacy_role IS NOT NULL
  AND legacy_role <> '';

-- STEP 3: Remove migrated auth_sessions & overrides tied only to migrated sub-users
DELETE a
FROM auth_sessions a
INNER JOIN users u ON u.user_id = a.user_id
WHERE u.legacy_source_table IN ('platform_sub_users', 'hotel_sub_users');

DELETE upo
FROM user_permission_overrides upo
INNER JOIN users u ON u.user_id = upo.user_id
WHERE u.legacy_source_table IN ('platform_sub_users', 'hotel_sub_users');

-- STEP 4: Remove only migrated sub-user copies (core users are NEVER deleted)
DELETE FROM users
WHERE legacy_source_table IN ('platform_sub_users', 'hotel_sub_users');
