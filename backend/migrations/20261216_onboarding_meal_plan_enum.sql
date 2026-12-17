-- ============================================================================
-- AIHMS Onboarding - OPTIONAL rate_plans.meal_plan ENUM Expansion
-- Target Table: rate_plans (does NOT touch users or properties)
-- Note: Not required for code-level operation; backend already preserves all
-- 8 meal-plan codes via code/rate_plan_code/label and maps enum safely.
-- ============================================================================

ALTER TABLE `rate_plans`
  MODIFY COLUMN `meal_plan` ENUM('EP', 'CP', 'MAP', 'AP', 'AI', 'UAI', 'BBP', 'DP')
  NOT NULL DEFAULT 'EP';
