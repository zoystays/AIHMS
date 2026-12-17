-- ============================================================================
-- AIHMS Option A Central Users Consolidation - READ-ONLY PREFLIGHT QUERIES
-- Target DB: apiaihms_db (MariaDB 10.11+)
-- STRICTLY READ-ONLY: Execute SELECT / SHOW queries only.
-- ============================================================================

-- 1. Existing users.role distribution (including any legacy 'admin' rows)
SELECT
  role,
  COUNT(*) AS user_count,
  SUM(property_id IS NULL) AS null_property_count
FROM users
GROUP BY role
ORDER BY user_count DESC;

-- 2. Explicit check for any legacy users.role = 'admin' accounts
SELECT
  user_id, username, email, role, property_id, account_status, created_at
FROM users
WHERE LOWER(role) = 'admin';

-- 3. All existing 'staff' accounts and validity of their property_id
SELECT
  u.user_id,
  u.username,
  u.email,
  u.role,
  u.property_id,
  u.account_status,
  CASE
    WHEN u.property_id IS NULL THEN 'MISSING_PROPERTY_ID'
    WHEN p.property_id IS NULL THEN 'INVALID_PROPERTY_ID'
    ELSE 'VALID_PROPERTY'
  END AS property_status,
  p.name AS property_name
FROM users u
LEFT JOIN properties p ON p.property_id = u.property_id
WHERE u.role IN ('staff', 'hotel_admin')
ORDER BY u.user_id;

-- 4. Existing hotel ownership relationships (properties.owner_id vs users.property_id)
SELECT
  p.property_id,
  p.name AS property_name,
  p.owner_id AS prop_owner_id,
  u.user_id AS matched_user_id,
  u.username AS matched_username,
  u.role AS matched_role
FROM properties p
LEFT JOIN users u ON u.user_id = p.owner_id
ORDER BY p.property_id;

SELECT
  u.user_id,
  u.username,
  u.email,
  u.role,
  u.property_id,
  p.name AS property_name
FROM users u
LEFT JOIN properties p ON p.property_id = u.property_id
WHERE u.role = 'hotel_owner'
ORDER BY u.user_id;

-- 5. Verify users.must_change_password and existing columns on users
SHOW COLUMNS FROM users;

-- 6. Sub-user table existence and counts
SELECT
  table_name,
  table_rows
FROM INFORMATION_SCHEMA.TABLES
WHERE table_schema = DATABASE()
  AND table_name IN (
    'users',
    'properties',
    'platform_sub_users',
    'hotel_sub_users',
    'platform_roles',
    'hotel_roles',
    'platform_user_permissions',
    'hotel_user_permissions',
    'auth_sessions',
    'platform_auth_sessions',
    'hotel_auth_sessions',
    'sub_user_audit_logs'
  );

-- 7. Case-insensitive EMAIL collisions across users, platform_sub_users, hotel_sub_users
SELECT
  LOWER(email) AS normalized_email,
  COUNT(*) AS occurrence_count,
  GROUP_CONCAT(CONCAT(source_table, ':', source_id, ':', email) ORDER BY source_table, source_id SEPARATOR ' | ') AS conflicting_accounts
FROM (
  SELECT 'users' AS source_table, user_id AS source_id, email FROM users
  UNION ALL
  SELECT 'platform_sub_users' AS source_table, id AS source_id, email FROM platform_sub_users
  UNION ALL
  SELECT 'hotel_sub_users' AS source_table, id AS source_id, email FROM hotel_sub_users
) all_emails
GROUP BY LOWER(email)
HAVING COUNT(*) > 1;

-- 8. Case-insensitive USERNAME collisions across users, platform_sub_users, hotel_sub_users
SELECT
  LOWER(username) AS normalized_username,
  COUNT(*) AS occurrence_count,
  GROUP_CONCAT(CONCAT(source_table, ':', source_id, ':', username) ORDER BY source_table, source_id SEPARATOR ' | ') AS conflicting_accounts
FROM (
  SELECT 'users' AS source_table, user_id AS source_id, username FROM users
  UNION ALL
  SELECT 'platform_sub_users' AS source_table, id AS source_id, username FROM platform_sub_users
  UNION ALL
  SELECT 'hotel_sub_users' AS source_table, id AS source_id, username FROM hotel_sub_users
) all_usernames
GROUP BY LOWER(username)
HAVING COUNT(*) > 1;

-- 9. Existing indexes & FK dependencies on users.user_id and properties.property_id
SHOW INDEX FROM users;

SELECT
  CONSTRAINT_NAME,
  TABLE_NAME,
  COLUMN_NAME,
  REFERENCED_TABLE_NAME,
  REFERENCED_COLUMN_NAME
FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE()
  AND REFERENCED_TABLE_NAME IN ('users', 'properties')
ORDER BY REFERENCED_TABLE_NAME, TABLE_NAME;

-- 10. Protected properties baseline (AIHMS DEMO PROPERTY & Property 101)
SELECT
  property_id, name, slug, owner_id, is_active
FROM properties
WHERE property_id = 101 OR UPPER(name) LIKE '%DEMO%';
