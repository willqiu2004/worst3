CREATE TABLE medicine_interaction (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  medicine_a_id BIGINT UNSIGNED NOT NULL,
  medicine_b_id BIGINT UNSIGNED NOT NULL,
  severity ENUM('contraindicated','caution') NOT NULL DEFAULT 'contraindicated',
  description VARCHAR(500) NOT NULL,
  created_by BIGINT UNSIGNED DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_medicine_interaction_pair (medicine_a_id, medicine_b_id),
  CONSTRAINT fk_interaction_medicine_a FOREIGN KEY (medicine_a_id) REFERENCES medicine(id) ON DELETE CASCADE,
  CONSTRAINT fk_interaction_medicine_b FOREIGN KEY (medicine_b_id) REFERENCES medicine(id) ON DELETE CASCADE,
  CONSTRAINT fk_interaction_creator FOREIGN KEY (created_by) REFERENCES `user`(id) ON DELETE SET NULL,
  CONSTRAINT chk_interaction_order CHECK (medicine_a_id < medicine_b_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='药品同服禁忌与相互作用';
