-- 智能药箱：RAG 用药知识问答增量迁移
-- 适用：已执行 medication_guard.sql 的 MySQL 8.0+ 数据库
-- 执行示例：mysql -u root -p medication_guard < 002_rag_module.sql

SET NAMES utf8mb4;
USE `medication_guard`;

-- 知识文件主表：保存原始文件位置、业务元数据、解析状态和是否允许参与检索。
-- 上传成功默认 enabled=0；只有 parse_status=SUCCESS 后才能由管理员启用。
CREATE TABLE IF NOT EXISTS `knowledge_document` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `document_name` VARCHAR(200) NOT NULL,
  `original_file_name` VARCHAR(255) NOT NULL,
  `stored_file_name` VARCHAR(100) NOT NULL,
  `file_path` VARCHAR(500) NOT NULL,
  `file_type` ENUM('pdf', 'docx', 'txt') NOT NULL,
  `file_size` BIGINT UNSIGNED NOT NULL,
  `file_sha256` CHAR(64) NOT NULL,
  `medicine_id` BIGINT UNSIGNED DEFAULT NULL,
  `medicine_name` VARCHAR(100) NOT NULL,
  `document_type` VARCHAR(50) NOT NULL,
  `source` VARCHAR(255) NOT NULL,
  `version` VARCHAR(50) DEFAULT NULL,
  `remark` VARCHAR(500) DEFAULT NULL,
  `parse_status` ENUM('PENDING', 'PROCESSING', 'SUCCESS', 'FAILED') NOT NULL DEFAULT 'PENDING',
  `parse_error` VARCHAR(1000) DEFAULT NULL,
  `enabled` TINYINT(1) NOT NULL DEFAULT 0,
  `uploaded_by` BIGINT UNSIGNED DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_knowledge_document_sha256` (`file_sha256`),
  KEY `idx_knowledge_document_medicine` (`medicine_name`),
  KEY `idx_knowledge_document_status` (`parse_status`, `enabled`),
  KEY `idx_knowledge_document_created` (`created_at`),
  CONSTRAINT `fk_knowledge_document_medicine`
    FOREIGN KEY (`medicine_id`) REFERENCES `medicine` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_knowledge_document_uploader`
    FOREIGN KEY (`uploaded_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='RAG 知识文件';

-- 文本分块事实表：保存可审计原文和 Chroma vector_id。
-- Chroma 只存向量副本；需要重建向量库时可以从本表和原始文件恢复。
CREATE TABLE IF NOT EXISTS `knowledge_chunk` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `document_id` BIGINT UNSIGNED NOT NULL,
  `chunk_index` INT UNSIGNED NOT NULL,
  `chunk_content` MEDIUMTEXT NOT NULL,
  `vector_id` VARCHAR(100) NOT NULL,
  `page_number` INT UNSIGNED DEFAULT NULL,
  `metadata_json` JSON DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_knowledge_chunk_position` (`document_id`, `chunk_index`),
  UNIQUE KEY `uk_knowledge_chunk_vector` (`vector_id`),
  KEY `idx_knowledge_chunk_document` (`document_id`),
  CONSTRAINT `fk_knowledge_chunk_document`
    FOREIGN KEY (`document_id`) REFERENCES `knowledge_document` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='RAG 文本分块';

-- 对话主表：每条记录只属于一个用户，title 首次问答后由问题前 100 字生成。
CREATE TABLE IF NOT EXISTS `rag_conversation` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `title` VARCHAR(100) NOT NULL DEFAULT '新对话',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_rag_conversation_user_time` (`user_id`, `updated_at`),
  CONSTRAINT `fk_rag_conversation_user`
    FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='RAG 对话';

-- 对话消息：问题和回答分两行保存，risk_level 记录本次问答是否命中高风险规则。
CREATE TABLE IF NOT EXISTS `rag_message` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `conversation_id` BIGINT UNSIGNED NOT NULL,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `role` ENUM('USER', 'ASSISTANT') NOT NULL,
  `content` MEDIUMTEXT NOT NULL,
  `risk_level` ENUM('LOW', 'HIGH') NOT NULL DEFAULT 'LOW',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_rag_message_conversation_time` (`conversation_id`, `created_at`),
  KEY `idx_rag_message_user_time` (`user_id`, `created_at`),
  CONSTRAINT `fk_rag_message_conversation`
    FOREIGN KEY (`conversation_id`) REFERENCES `rag_conversation` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_rag_message_user`
    FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='RAG 对话消息';

-- 回答引用快照：记录助手回答实际使用的文档、分块、页码和相关度。
-- 文档后来停用时历史引用仍然保留；文档删除后 document_id/chunk_id 置空。
CREATE TABLE IF NOT EXISTS `rag_message_reference` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `message_id` BIGINT UNSIGNED NOT NULL,
  `document_id` BIGINT UNSIGNED DEFAULT NULL,
  `chunk_id` BIGINT UNSIGNED DEFAULT NULL,
  `document_name` VARCHAR(200) NOT NULL,
  `medicine_name` VARCHAR(100) DEFAULT NULL,
  `source` VARCHAR(255) DEFAULT NULL,
  `page_number` INT UNSIGNED DEFAULT NULL,
  `relevance_score` DECIMAL(8,6) DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_rag_reference_message` (`message_id`),
  KEY `idx_rag_reference_document` (`document_id`),
  CONSTRAINT `fk_rag_reference_message`
    FOREIGN KEY (`message_id`) REFERENCES `rag_message` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_rag_reference_document`
    FOREIGN KEY (`document_id`) REFERENCES `knowledge_document` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_rag_reference_chunk`
    FOREIGN KEY (`chunk_id`) REFERENCES `knowledge_chunk` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='RAG 回答引用';
