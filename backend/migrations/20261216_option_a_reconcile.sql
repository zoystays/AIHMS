-- ============================================================================
-- AIHMS Option A Central Users Consolidation - POST-MIGRATION RECONCILIATION
-- STRICTLY READ-ONLY VERIFICATION QUERIES
-- ============================================================================

-- 1. Role distribution (only the 5 canonical roles should remain)
SELECT role, legacy_role, legacy_source_table, COUNT(*) AS cnt
FROM users
GROUP BY role, legacy_role, legacy_source_table
ORDER BY role, legacy_source_table;

-- 2. Parity check for platform_sub_users & hotel_sub_users (expected 0 missing)
SELECT
  'platform_sub_users' AS source_table,
  (SELECT COUNT(*) FROM platform_sub_users) AS source_count,
  (SELECT COUNT(*) FROM users WHERE legacy_source_table = 'platform_sub_users') AS migrated_count;

SELECT
  'hotel_sub_users' AS source_table,
  (SELECT COUNT(*) FROM hotel_sub_users) AS source_count,
  (SELECT COUNT(*) FROM users WHERE legacy_source_table = 'hotel_sub_users') AS migrated_count;

-- 3. Identify any sub-user rows skipped due to collision
SELECT psu.id, psu.username, psu.email
FROM platform_sub_users psu
LEFT JOIN users u ON u.legacy_source_table = 'platform_sub_users' AND u.legacy_source_id = psu.id
WHERE u.user_id IS NULL;

SELECT hsu.id, hsu.property_id, hsu.username, hsu.email
FROM hotel_sub_users hsu
LEFT JOIN users u ON u.legacy_source_table = 'hotel_sub_users' AND u.legacy_source_id = hsu.id
WHERE u.user_id IS NULL;

-- 4. Verify unassigned staff are flagged and cannot bypass property assignment
SELECT user_id, username, email, role, property_id, needs_property_assignment
FROM users
WHERE role = 'HOTEL_USER' AND (property_id IS NULL OR needs_property_assignment = 1);

-- 5. Verify every HOTEL_OWNER has at least one hotel_ownerships row
SELECT u.user_id, u.username, u.email, COUNT(ho.id) AS ownership_count
FROM users u
LEFT JOIN hotel_ownerships ho ON ho.user_id = u.user_id AND ho.status = 'active'
WHERE u.role = 'HOTEL_OWNER'
GROUP BY u.user_id, u.username, u.email
HAVING ownership_count = 0;

-- 6. Verify permission override counts match
SELECT
  (SELECT COUNT(*) FROM platform_user_permissions) AS legacy_platform_overrides,
  (SELECT COUNT(*) FROM user_permission_overrides WHERE system_scope = 'platform') AS central_platform_overrides,
  (SELECT COUNT(*) FROM hotel_user_permissions) AS legacy_hotel_overrides,
  (SELECT COUNT(*) FROM user_permission_overrides WHERE system_scope = 'hotel') AS central_hotel_overrides;

-- 7. Verify protected properties remain untouched
SELECT property_id, name, slug, owner_id, is_active
FROM properties
WHERE property_id = 101 OR UPPER(name) LIKE '%DEMO%';
