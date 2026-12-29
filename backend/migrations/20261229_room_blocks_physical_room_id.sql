-- Additive migration: add nullable physical_room_id to room_blocks
-- Preserves all existing category-level room_blocks records.
ALTER TABLE room_blocks
  ADD COLUMN IF NOT EXISTS physical_room_id BIGINT UNSIGNED NULL DEFAULT NULL,
  ADD INDEX idx_room_blocks_physical_room (physical_room_id),
  ADD CONSTRAINT fk_room_blocks_physical_room
    FOREIGN KEY (physical_room_id) REFERENCES physical_rooms(room_id)
    ON DELETE SET NULL;
