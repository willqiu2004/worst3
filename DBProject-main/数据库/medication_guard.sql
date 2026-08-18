-- “智能药箱”用药安全守护平台（第一版）
-- MySQL 8.0+
-- 执行方式示例：mysql -u root -p < medication_guard.sql
-- 注意：本脚本会先删除同名的 12 张业务表；仅用于首次初始化，已有数据时请勿重复执行。
--
-- 初始化管理员：
--   手机号：13800000000
--   密码：Admin123
-- 系统会强制首次登录后先修改密码。

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `medication_guard`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE `medication_guard`;

DROP TABLE IF EXISTS `operation_log`;
DROP TABLE IF EXISTS `doctor_guidance`;
DROP TABLE IF EXISTS `notification`;
DROP TABLE IF EXISTS `medication_record`;
DROP TABLE IF EXISTS `medication_task`;
DROP TABLE IF EXISTS `medication_time`;
DROP TABLE IF EXISTS `medication_plan`;
DROP TABLE IF EXISTS `medicine_interaction`;
DROP TABLE IF EXISTS `medicine`;
DROP TABLE IF EXISTS `doctor_patient_relation`;
DROP TABLE IF EXISTS `family_relation`;
DROP TABLE IF EXISTS `doctor_profile`;
DROP TABLE IF EXISTS `user`;

-- 1. 账户与角色
CREATE TABLE `user` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '用户主键',
  `phone` VARCHAR(20) NOT NULL COMMENT '登录手机号',
  `password_hash` VARCHAR(255) NOT NULL COMMENT 'Werkzeug 密码哈希',
  `recovery_code_hash` VARCHAR(255) DEFAULT NULL COMMENT '一次性恢复码哈希',
  `session_version` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '会话失效版本',
  `must_change_password` TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否必须修改初始密码',
  `role` ENUM('elder', 'child', 'doctor', 'admin') NOT NULL COMMENT '老人、子女、医生、管理员',
  `status` ENUM('active', 'disabled') NOT NULL DEFAULT 'active' COMMENT '账号状态',
  `name` VARCHAR(50) NOT NULL COMMENT '姓名',
  `gender` ENUM('male', 'female', 'unknown') NOT NULL DEFAULT 'unknown' COMMENT '性别',
  `age` TINYINT UNSIGNED DEFAULT NULL COMMENT '年龄',
  `email` VARCHAR(120) DEFAULT NULL COMMENT '邮箱',
  `emergency_contact` VARCHAR(100) DEFAULT NULL COMMENT '紧急联系人',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_phone` (`phone`),
  KEY `idx_user_role_status` (`role`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户';

CREATE TABLE `doctor_profile` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT '医生用户',
  `license_no` VARCHAR(80) NOT NULL COMMENT '执业证书编号',
  `institution` VARCHAR(120) NOT NULL COMMENT '执业机构',
  `specialty` VARCHAR(100) DEFAULT NULL COMMENT '科室或专业',
  `practice_info` VARCHAR(500) DEFAULT NULL COMMENT '其他执业信息',
  `audit_status` ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
  `audit_reason` VARCHAR(255) DEFAULT NULL,
  `audited_by` BIGINT UNSIGNED DEFAULT NULL,
  `audited_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_doctor_profile_user` (`user_id`),
  UNIQUE KEY `uk_doctor_license` (`license_no`),
  KEY `idx_doctor_audit` (`audit_status`),
  CONSTRAINT `fk_doctor_profile_user`
    FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_doctor_auditor`
    FOREIGN KEY (`audited_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='医生执业信息';

-- 2. 家庭和医患绑定
CREATE TABLE `family_relation` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `elder_id` BIGINT UNSIGNED NOT NULL,
  `child_id` BIGINT UNSIGNED NOT NULL,
  `status` ENUM('pending', 'accepted', 'rejected', 'cancelled') NOT NULL DEFAULT 'pending',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `responded_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_family_pair` (`elder_id`, `child_id`),
  KEY `idx_family_child_status` (`child_id`, `status`),
  KEY `idx_family_elder_status` (`elder_id`, `status`),
  CONSTRAINT `fk_family_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_family_child`
    FOREIGN KEY (`child_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='子女与老人绑定关系';

CREATE TABLE `doctor_patient_relation` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `doctor_id` BIGINT UNSIGNED NOT NULL,
  `elder_id` BIGINT UNSIGNED NOT NULL,
  `doctor_confirmed` TINYINT(1) NOT NULL DEFAULT 0,
  `elder_confirmed` TINYINT(1) NOT NULL DEFAULT 0,
  `status` ENUM('pending', 'accepted', 'rejected', 'cancelled') NOT NULL DEFAULT 'pending',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_doctor_patient_pair` (`doctor_id`, `elder_id`),
  KEY `idx_doctor_relation_status` (`doctor_id`, `status`),
  KEY `idx_elder_relation_status` (`elder_id`, `status`),
  CONSTRAINT `fk_relation_doctor`
    FOREIGN KEY (`doctor_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_relation_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='医生与老人双向确认关系';

-- 3. 药品与计划
CREATE TABLE `medicine` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL COMMENT '药品通用名称',
  `specification` VARCHAR(100) NOT NULL COMMENT '规格',
  `category` VARCHAR(80) NOT NULL COMMENT '基础药品分类',
  `barcode` VARCHAR(255) DEFAULT NULL COMMENT '商品条码、二维码内容或药品追溯码',
  `description` VARCHAR(500) DEFAULT NULL,
  `status` ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
  `created_by` BIGINT UNSIGNED DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_medicine_barcode` (`barcode`),
  UNIQUE KEY `uk_medicine_name_specification` (`name`, `specification`),
  KEY `idx_medicine_name` (`name`),
  KEY `idx_medicine_category_status` (`category`, `status`),
  CONSTRAINT `fk_medicine_creator`
    FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='药品基础信息及分类';

CREATE TABLE `medicine_interaction` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `medicine_a_id` BIGINT UNSIGNED NOT NULL,
  `medicine_b_id` BIGINT UNSIGNED NOT NULL,
  `severity` ENUM('contraindicated','caution') NOT NULL DEFAULT 'contraindicated',
  `description` VARCHAR(500) NOT NULL,
  `created_by` BIGINT UNSIGNED DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_medicine_interaction_pair` (`medicine_a_id`,`medicine_b_id`),
  CONSTRAINT `fk_interaction_medicine_a` FOREIGN KEY (`medicine_a_id`) REFERENCES `medicine` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_interaction_medicine_b` FOREIGN KEY (`medicine_b_id`) REFERENCES `medicine` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_interaction_creator` FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE SET NULL,
  CONSTRAINT `chk_interaction_order` CHECK (`medicine_a_id` < `medicine_b_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='药品同服禁忌与相互作用';

CREATE TABLE `medication_plan` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `elder_id` BIGINT UNSIGNED NOT NULL COMMENT '服药老人',
  `created_by` BIGINT UNSIGNED NOT NULL COMMENT '老人本人或已绑定子女',
  `medicine_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '可选的基础药品',
  `medicine_name` VARCHAR(100) NOT NULL COMMENT '计划中的药品名称快照',
  `specification` VARCHAR(100) NOT NULL COMMENT '计划中的规格快照',
  `dose` VARCHAR(100) NOT NULL COMMENT '每次用量',
  `meal_timing` ENUM('before', 'after') NOT NULL COMMENT '餐前或餐后',
  `start_date` DATE NOT NULL,
  `end_date` DATE NOT NULL,
  `expiry_date` DATE NOT NULL COMMENT '当前药品有效期',
  `status` ENUM('active', 'inactive', 'archived') NOT NULL DEFAULT 'active',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_plan_elder_status_date` (`elder_id`, `status`, `start_date`, `end_date`),
  KEY `idx_plan_expiry` (`expiry_date`),
  CONSTRAINT `fk_plan_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_plan_creator`
    FOREIGN KEY (`created_by`) REFERENCES `user` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_plan_medicine`
    FOREIGN KEY (`medicine_id`) REFERENCES `medicine` (`id`) ON DELETE SET NULL,
  CONSTRAINT `chk_plan_dates` CHECK (`end_date` >= `start_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用药计划';

CREATE TABLE `medication_time` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `plan_id` BIGINT UNSIGNED NOT NULL,
  `take_time` TIME NOT NULL COMMENT '每日服药时刻',
  `status` ENUM('active', 'inactive') NOT NULL DEFAULT 'active' COMMENT '停用时点但保留历史任务',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_plan_take_time` (`plan_id`, `take_time`),
  KEY `idx_time_plan_status` (`plan_id`, `status`),
  CONSTRAINT `fk_time_plan`
    FOREIGN KEY (`plan_id`) REFERENCES `medication_plan` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='计划服药时点';

-- 4. 每日任务、服药记录与通知
CREATE TABLE `medication_task` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `plan_id` BIGINT UNSIGNED NOT NULL,
  `time_id` BIGINT UNSIGNED NOT NULL,
  `elder_id` BIGINT UNSIGNED NOT NULL,
  `medicine_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '生成任务时的基础药品主键快照',
  `medicine_name` VARCHAR(100) NOT NULL COMMENT '生成任务时的药品名称快照',
  `specification` VARCHAR(100) NOT NULL COMMENT '生成任务时的规格快照',
  `dose` VARCHAR(100) NOT NULL COMMENT '生成任务时的每次用量快照',
  `meal_timing` ENUM('before', 'after') NOT NULL COMMENT '生成任务时的餐前/餐后快照',
  `category` VARCHAR(80) DEFAULT NULL COMMENT '生成任务时的分类快照',
  `barcode` VARCHAR(80) DEFAULT NULL COMMENT '生成任务时的条码快照',
  `scheduled_at` DATETIME NOT NULL COMMENT '应服时间',
  `status` ENUM('pending', 'taken', 'delayed', 'missed', 'cancelled') NOT NULL DEFAULT 'pending',
  `confirmed_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_daily_task` (`plan_id`, `time_id`, `scheduled_at`),
  KEY `idx_task_elder_date_status` (`elder_id`, `scheduled_at`, `status`),
  KEY `idx_task_status_time_elder` (`status`, `scheduled_at`, `elder_id`),
  CONSTRAINT `fk_task_plan`
    FOREIGN KEY (`plan_id`) REFERENCES `medication_plan` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_task_time`
    FOREIGN KEY (`time_id`) REFERENCES `medication_time` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_task_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='每日待服药任务';

CREATE TABLE `medication_record` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `task_id` BIGINT UNSIGNED NOT NULL,
  `elder_id` BIGINT UNSIGNED NOT NULL,
  `operator_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '确认人；系统标漏时为空',
  `status` ENUM('taken', 'delayed', 'missed', 'cancelled') NOT NULL,
  `recorded_at` DATETIME NOT NULL COMMENT '确认或标记时间',
  `note` VARCHAR(255) DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_record_task` (`task_id`),
  KEY `idx_record_elder_time` (`elder_id`, `recorded_at`),
  CONSTRAINT `fk_record_task`
    FOREIGN KEY (`task_id`) REFERENCES `medication_task` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_record_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_record_operator`
    FOREIGN KEY (`operator_id`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='服药确认与漏服记录';

CREATE TABLE `notification` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT '接收人',
  `sender_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '关怀或指导发送人',
  `type` ENUM(
    'medication_reminder',
    'missed',
    'expiry',
    'plan_ending',
    'care',
    'guidance',
    'binding'
  ) NOT NULL,
  `title` VARCHAR(100) NOT NULL,
  `content` VARCHAR(500) NOT NULL,
  `priority` ENUM('low', 'normal', 'high', 'urgent') NOT NULL DEFAULT 'normal',
  `status` ENUM('unread', 'read') NOT NULL DEFAULT 'unread',
  `related_type` VARCHAR(50) DEFAULT NULL,
  `related_id` BIGINT UNSIGNED DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `read_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_notification_user_status_priority` (`user_id`, `status`, `priority`, `created_at`),
  CONSTRAINT `fk_notification_receiver`
    FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_notification_sender`
    FOREIGN KEY (`sender_id`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='站内提醒与通知';

-- 5. 医生指导
CREATE TABLE `doctor_guidance` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `doctor_id` BIGINT UNSIGNED NOT NULL,
  `elder_id` BIGINT UNSIGNED NOT NULL,
  `content` VARCHAR(200) NOT NULL COMMENT '文字指导，最多200字',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_guidance_elder_time` (`elder_id`, `created_at`),
  KEY `idx_guidance_doctor_time` (`doctor_id`, `created_at`),
  CONSTRAINT `fk_guidance_doctor`
    FOREIGN KEY (`doctor_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_guidance_elder`
    FOREIGN KEY (`elder_id`) REFERENCES `user` (`id`) ON DELETE CASCADE,
  CONSTRAINT `chk_guidance_length` CHECK (CHAR_LENGTH(`content`) BETWEEN 1 AND 200)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='社区医生文字指导';

-- 6. 关键后台操作
CREATE TABLE `operation_log` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED DEFAULT NULL,
  `action` VARCHAR(100) NOT NULL,
  `method` VARCHAR(10) NOT NULL,
  `path` VARCHAR(255) NOT NULL,
  `target_type` VARCHAR(50) DEFAULT NULL,
  `target_id` BIGINT UNSIGNED DEFAULT NULL,
  `detail` VARCHAR(500) DEFAULT NULL,
  `ip_address` VARCHAR(45) DEFAULT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_operation_user_time` (`user_id`, `created_at`),
  KEY `idx_operation_action_time` (`action`, `created_at`),
  CONSTRAINT `fk_operation_user`
    FOREIGN KEY (`user_id`) REFERENCES `user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='关键后台操作日志';

-- 初始化管理员。password_hash 对应 Admin123。
INSERT INTO `user` (
  `id`, `phone`, `password_hash`, `must_change_password`, `role`, `status`,
  `name`, `gender`, `age`, `email`, `emergency_contact`
) VALUES (
  1,
  '13800000000',
  'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573',
  1,
  'admin',
  'active',
  '系统管理员',
  'unknown',
  NULL,
  'admin@medguard.local',
  NULL
);

-- 少量基础药品仅用于首版扫码/检索演示，可由管理员继续维护。
INSERT INTO `medicine`
  (`name`, `specification`, `category`, `barcode`, `description`, `status`, `created_by`)
VALUES
  ('阿司匹林肠溶片', '100mg×30片', '心脑血管用药', '6900000000017', '基础药品示例', 'active', 1),
  ('盐酸二甲双胍片', '0.5g×20片', '内分泌用药', '6900000000024', '基础药品示例', 'active', 1),
  ('苯磺酸氨氯地平片', '5mg×14片', '心脑血管用药', '6900000000031', '基础药品示例', 'active', 1);

SET FOREIGN_KEY_CHECKS = 1;
