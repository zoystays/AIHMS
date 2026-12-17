-- ============================================================================
-- AIHMS Onboarding - Rollback for rate_plans.meal_plan ENUM Expansion
-- ============================================================================

UPDATE `rate_plans`
SET `meal_plan` = CASE `meal_plan`
  WHEN 'AI' THEN 'AP'
  WHEN 'UAI' THEN 'AP'
  WHEN 'BBP' THEN 'CP'
  WHEN 'DP' THEN 'MAP'
  ELSE `meal_plan`
END
WHERE `meal_plan` IN ('AI', 'UAI', 'BBP', 'DP');

ALTER TABLE `rate_plans`
  MODIFY COLUMN `meal_plan` ENUM('EP', 'CP', 'MAP', 'AP')
  NOT NULL DEFAULT 'EP';
