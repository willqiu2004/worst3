ALTER TABLE doctor_profile
  ADD COLUMN credential_original_name VARCHAR(255) DEFAULT NULL AFTER practice_info,
  ADD COLUMN credential_file_path VARCHAR(500) DEFAULT NULL AFTER credential_original_name,
  ADD COLUMN credential_sha256 CHAR(64) DEFAULT NULL AFTER credential_file_path,
  ADD COLUMN ocr_text TEXT DEFAULT NULL AFTER credential_sha256,
  ADD COLUMN ocr_license_no VARCHAR(80) DEFAULT NULL AFTER ocr_text,
  ADD COLUMN ocr_institution VARCHAR(120) DEFAULT NULL AFTER ocr_license_no,
  ADD KEY idx_doctor_credential_sha256 (credential_sha256);
