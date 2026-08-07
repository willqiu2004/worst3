-- 智能药箱——课堂演示数据
-- MySQL 8.0+
-- 前置条件：已经执行 medication_guard.sql 和 migrations/002_rag_module.sql。
-- 特点：使用 900000 段固定 ID，可重复执行；不会清空现有业务数据。
-- 所有演示账号密码均为 Admin123（复用项目初始化脚本中的 Werkzeug 哈希）。

SET NAMES utf8mb4;
USE `medication_guard`;
START TRANSACTION;

-- 1. 四种角色账号，以及第二位老人和待审核医生。
INSERT INTO `user` (
  `id`, `phone`, `password_hash`, `recovery_code_hash`, `session_version`,
  `must_change_password`, `role`, `status`, `name`, `gender`, `age`,
  `email`, `emergency_contact`, `created_at`, `updated_at`
) VALUES
  (900001, '13990000001', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 1, 'admin',  'active', '演示管理员', 'unknown', NULL, 'demo-admin@medguard.local', NULL, NOW(), NOW()),
  (900002, '13990000002', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 0, 'elder',  'active', '张建国',     'male',    68,   'zhangjg@example.com', '女儿张敏 13990000003', NOW(), NOW()),
  (900003, '13990000003', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 0, 'child',  'active', '张敏',       'female',  40,   'zhangmin@example.com', '父亲张建国 13990000002', NOW(), NOW()),
  (900004, '13990000004', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 0, 'doctor', 'active', '李医生',     'female',  38,   'doctor-li@example.com', '市中心医院 010-12345678', NOW(), NOW()),
  (900005, '13990000005', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 0, 'elder',  'active', '王秀兰',     'female',  72,   NULL, '儿子王强 13900001111', NOW(), NOW()),
  (900006, '13990000006', 'pbkdf2:sha256:600000$medguard2026$048855627317c507ba2fcc606aad2fb62b5290a1f6262462dcf8a096e87ed573', NULL, 0, 0, 'doctor', 'active', '周医生',     'male',    35,   'doctor-zhou@example.com', NULL, NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `phone`=VALUES(`phone`), `password_hash`=VALUES(`password_hash`),
  `must_change_password`=0, `role`=VALUES(`role`), `status`='active',
  `name`=VALUES(`name`), `gender`=VALUES(`gender`), `age`=VALUES(`age`),
  `email`=VALUES(`email`), `emergency_contact`=VALUES(`emergency_contact`),
  `updated_at`=NOW();

-- 2. 医生资质：一条已审核、一条待审核，便于演示管理员审核功能。
INSERT INTO `doctor_profile` (
  `id`, `user_id`, `license_no`, `institution`, `specialty`, `practice_info`,
  `audit_status`, `audit_reason`, `audited_by`, `audited_at`, `created_at`, `updated_at`
) VALUES
  (900001, 900004, 'DEMO-LICENSE-001', '市中心医院', '老年医学科', '擅长慢病用药管理', 'approved', '课堂演示：资质审核通过', 900001, NOW(), NOW(), NOW()),
  (900002, 900006, 'DEMO-LICENSE-002', '社区卫生服务中心', '全科医学', '课堂演示待审核资料', 'pending', NULL, NULL, NULL, NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `institution`=VALUES(`institution`), `specialty`=VALUES(`specialty`),
  `practice_info`=VALUES(`practice_info`), `audit_status`=VALUES(`audit_status`),
  `audit_reason`=VALUES(`audit_reason`), `audited_by`=VALUES(`audited_by`),
  `audited_at`=VALUES(`audited_at`), `updated_at`=NOW();

-- 3. 家庭关系和医患关系：同时准备已接受和待处理状态。
INSERT INTO `family_relation` (`id`, `elder_id`, `child_id`, `status`, `created_at`, `responded_at`) VALUES
  (900001, 900002, 900003, 'accepted', DATE_SUB(NOW(), INTERVAL 30 DAY), DATE_SUB(NOW(), INTERVAL 29 DAY)),
  (900002, 900005, 900003, 'pending',  DATE_SUB(NOW(), INTERVAL 1 DAY), NULL)
ON DUPLICATE KEY UPDATE
  `status`=VALUES(`status`), `responded_at`=VALUES(`responded_at`);

INSERT INTO `doctor_patient_relation` (
  `id`, `doctor_id`, `elder_id`, `doctor_confirmed`, `elder_confirmed`,
  `status`, `created_at`, `updated_at`
) VALUES
  (900001, 900004, 900002, 1, 1, 'accepted', DATE_SUB(NOW(), INTERVAL 20 DAY), NOW()),
  (900002, 900004, 900005, 1, 0, 'pending',  DATE_SUB(NOW(), INTERVAL 2 DAY), NOW())
ON DUPLICATE KEY UPDATE
  `doctor_confirmed`=VALUES(`doctor_confirmed`),
  `elder_confirmed`=VALUES(`elder_confirmed`),
  `status`=VALUES(`status`), `updated_at`=NOW();

-- 4. 基础药品。名称与后续上传的三份 RAG 演示资料保持完全一致。
INSERT INTO `medicine` (
  `id`, `name`, `specification`, `category`, `barcode`, `description`,
  `status`, `created_by`, `created_at`, `updated_at`
) VALUES
  (900001, '阿司匹林肠溶片',     '100mg×30片', '心脑血管用药', '6979000000011', '课堂演示：抗血小板用药基础资料', 'active',   900001, NOW(), NOW()),
  (900002, '盐酸二甲双胍片',     '0.5g×20片',  '内分泌用药',   '6979000000028', '课堂演示：2型糖尿病常用药',      'active',   900001, NOW(), NOW()),
  (900003, '苯磺酸氨氯地平片',   '5mg×14片',   '心脑血管用药', '6979000000035', '课堂演示：钙通道阻滞剂',         'active',   900001, NOW(), NOW()),
  (900004, '布洛芬缓释胶囊',     '0.3g×20粒',  '解热镇痛药',   '6979000000042', '课堂演示：非甾体抗炎药',         'active',   900001, NOW(), NOW()),
  (900005, '停用药品演示',       '10mg×10片',  '其他',         '6979000000059', '课堂演示：管理员停用状态',       'inactive', 900001, NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `name`=VALUES(`name`), `specification`=VALUES(`specification`),
  `category`=VALUES(`category`), `description`=VALUES(`description`),
  `status`=VALUES(`status`), `created_by`=VALUES(`created_by`), `updated_at`=NOW();

-- 5. 张建国的三条有效用药计划。
INSERT INTO `medication_plan` (
  `id`, `elder_id`, `created_by`, `medicine_id`, `medicine_name`,
  `specification`, `dose`, `meal_timing`, `start_date`, `end_date`,
  `expiry_date`, `status`, `created_at`, `updated_at`
) VALUES
  (900001, 900002, 900003, 900001, '阿司匹林肠溶片',   '100mg×30片', '每次1片', 'after', DATE_SUB(CURDATE(), INTERVAL 30 DAY), DATE_ADD(CURDATE(), INTERVAL 90 DAY), DATE_ADD(CURDATE(), INTERVAL 180 DAY), 'active', NOW(), NOW()),
  (900002, 900002, 900002, 900002, '盐酸二甲双胍片',   '0.5g×20片',  '每次1片', 'after', DATE_SUB(CURDATE(), INTERVAL 30 DAY), DATE_ADD(CURDATE(), INTERVAL 90 DAY), DATE_ADD(CURDATE(), INTERVAL 120 DAY), 'active', NOW(), NOW()),
  (900003, 900002, 900003, 900003, '苯磺酸氨氯地平片', '5mg×14片',   '每次1片', 'after', DATE_SUB(CURDATE(), INTERVAL 30 DAY), DATE_ADD(CURDATE(), INTERVAL 90 DAY), DATE_ADD(CURDATE(), INTERVAL 25 DAY),  'active', NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `elder_id`=VALUES(`elder_id`), `created_by`=VALUES(`created_by`),
  `medicine_id`=VALUES(`medicine_id`), `medicine_name`=VALUES(`medicine_name`),
  `specification`=VALUES(`specification`), `dose`=VALUES(`dose`),
  `meal_timing`=VALUES(`meal_timing`), `start_date`=VALUES(`start_date`),
  `end_date`=VALUES(`end_date`), `expiry_date`=VALUES(`expiry_date`),
  `status`='active', `updated_at`=NOW();

INSERT INTO `medication_time` (`id`, `plan_id`, `take_time`, `status`, `created_at`, `updated_at`) VALUES
  (900001, 900001, '08:00:00', 'active', NOW(), NOW()),
  (900002, 900002, '08:30:00', 'active', NOW(), NOW()),
  (900003, 900002, '18:30:00', 'active', NOW(), NOW()),
  (900004, 900003, '07:30:00', 'active', NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `plan_id`=VALUES(`plan_id`), `take_time`=VALUES(`take_time`),
  `status`='active', `updated_at`=NOW();

-- 6. 今日任务覆盖已服、延迟、待服、漏服四种状态，昨日再准备一条已服记录。
INSERT INTO `medication_task` (
  `id`, `plan_id`, `time_id`, `elder_id`, `medicine_id`, `medicine_name`,
  `specification`, `dose`, `meal_timing`, `category`, `barcode`,
  `scheduled_at`, `status`, `confirmed_at`, `created_at`, `updated_at`
) VALUES
  (900001, 900001, 900001, 900002, 900001, '阿司匹林肠溶片',   '100mg×30片', '每次1片', 'after', '心脑血管用药', '6979000000011', TIMESTAMP(CURDATE(), '08:00:00'), 'taken',   TIMESTAMP(CURDATE(), '08:05:00'), NOW(), NOW()),
  (900002, 900002, 900002, 900002, 900002, '盐酸二甲双胍片',   '0.5g×20片',  '每次1片', 'after', '内分泌用药',   '6979000000028', TIMESTAMP(CURDATE(), '08:30:00'), 'delayed', TIMESTAMP(CURDATE(), '09:00:00'), NOW(), NOW()),
  (900003, 900002, 900003, 900002, 900002, '盐酸二甲双胍片',   '0.5g×20片',  '每次1片', 'after', '内分泌用药',   '6979000000028', TIMESTAMP(CURDATE(), '18:30:00'), 'pending', NULL, NOW(), NOW()),
  (900004, 900003, 900004, 900002, 900003, '苯磺酸氨氯地平片', '5mg×14片',   '每次1片', 'after', '心脑血管用药', '6979000000035', TIMESTAMP(CURDATE(), '07:30:00'), 'missed',  TIMESTAMP(CURDATE(), '09:30:00'), NOW(), NOW()),
  (900005, 900001, 900001, 900002, 900001, '阿司匹林肠溶片',   '100mg×30片', '每次1片', 'after', '心脑血管用药', '6979000000011', TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '08:00:00'), 'taken', TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '08:03:00'), NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `plan_id`=VALUES(`plan_id`), `time_id`=VALUES(`time_id`),
  `elder_id`=VALUES(`elder_id`), `medicine_id`=VALUES(`medicine_id`),
  `medicine_name`=VALUES(`medicine_name`), `specification`=VALUES(`specification`),
  `dose`=VALUES(`dose`), `meal_timing`=VALUES(`meal_timing`),
  `category`=VALUES(`category`), `barcode`=VALUES(`barcode`),
  `scheduled_at`=VALUES(`scheduled_at`), `status`=VALUES(`status`),
  `confirmed_at`=VALUES(`confirmed_at`), `updated_at`=NOW();

INSERT INTO `medication_record` (
  `id`, `task_id`, `elder_id`, `operator_id`, `status`, `recorded_at`, `note`, `created_at`
) VALUES
  (900001, 900001, 900002, 900002, 'taken',   TIMESTAMP(CURDATE(), '08:05:00'), '按时服用', NOW()),
  (900002, 900002, 900002, 900003, 'delayed', TIMESTAMP(CURDATE(), '09:00:00'), '子女协助确认，延迟30分钟', NOW()),
  (900003, 900004, 900002, NULL,   'missed',  TIMESTAMP(CURDATE(), '09:30:00'), '系统演示漏服记录', NOW()),
  (900004, 900005, 900002, 900002, 'taken',   TIMESTAMP(DATE_SUB(CURDATE(), INTERVAL 1 DAY), '08:03:00'), '昨日按时服用', NOW())
ON DUPLICATE KEY UPDATE
  `task_id`=VALUES(`task_id`), `elder_id`=VALUES(`elder_id`),
  `operator_id`=VALUES(`operator_id`), `status`=VALUES(`status`),
  `recorded_at`=VALUES(`recorded_at`), `note`=VALUES(`note`);

-- 7. 通知、医生指导和后台操作日志。
INSERT INTO `notification` (
  `id`, `user_id`, `sender_id`, `type`, `title`, `content`, `priority`,
  `status`, `related_type`, `related_id`, `created_at`, `read_at`
) VALUES
  (900001, 900002, NULL,   'medication_reminder', '晚间服药提醒', '18:30需要服用盐酸二甲双胍片，每次1片。', 'normal', 'unread', 'medication_task', 900003, NOW(), NULL),
  (900002, 900003, NULL,   'missed',              '家人出现漏服', '张建国今日的苯磺酸氨氯地平片任务已标记为漏服。', 'high', 'unread', 'medication_task', 900004, NOW(), NULL),
  (900003, 900002, NULL,   'expiry',              '药品临近有效期', '苯磺酸氨氯地平片将在25天后到期，请及时检查。', 'high', 'unread', 'medication_plan', 900003, NOW(), NULL),
  (900004, 900002, 900004, 'guidance',            '医生用药指导', '李医生发送了一条新的慢病用药指导。', 'normal', 'read', 'doctor_guidance', 900001, DATE_SUB(NOW(), INTERVAL 1 DAY), NOW()),
  (900005, 900005, 900004, 'binding',             '医患绑定待确认', '李医生申请与您建立医患关系。', 'normal', 'unread', 'doctor_patient_relation', 900002, NOW(), NULL)
ON DUPLICATE KEY UPDATE
  `user_id`=VALUES(`user_id`), `sender_id`=VALUES(`sender_id`),
  `type`=VALUES(`type`), `title`=VALUES(`title`), `content`=VALUES(`content`),
  `priority`=VALUES(`priority`), `status`=VALUES(`status`),
  `related_type`=VALUES(`related_type`), `related_id`=VALUES(`related_id`),
  `created_at`=VALUES(`created_at`), `read_at`=VALUES(`read_at`);

INSERT INTO `doctor_guidance` (`id`, `doctor_id`, `elder_id`, `content`, `created_at`) VALUES
  (900001, 900004, 900002, '请按计划规律服药并记录血压、血糖；如出现明显不适，请及时联系医生，不要自行调整剂量。', DATE_SUB(NOW(), INTERVAL 1 DAY))
ON DUPLICATE KEY UPDATE
  `doctor_id`=VALUES(`doctor_id`), `elder_id`=VALUES(`elder_id`),
  `content`=VALUES(`content`), `created_at`=VALUES(`created_at`);

INSERT INTO `operation_log` (
  `id`, `user_id`, `action`, `method`, `path`, `target_type`, `target_id`,
  `detail`, `ip_address`, `created_at`
) VALUES
  (900001, 900001, 'demo_seed', 'SQL', '/database/demo_seed.sql', 'demo_data', 900001, '导入课堂演示业务数据', '127.0.0.1', NOW()),
  (900002, 900001, 'doctor_audit', 'PUT', '/api/admin/doctors/900004/audit', 'doctor_profile', 900001, '演示医生资质审核通过', '127.0.0.1', DATE_SUB(NOW(), INTERVAL 2 DAY))
ON DUPLICATE KEY UPDATE
  `user_id`=VALUES(`user_id`), `action`=VALUES(`action`),
  `method`=VALUES(`method`), `path`=VALUES(`path`),
  `target_type`=VALUES(`target_type`), `target_id`=VALUES(`target_id`),
  `detail`=VALUES(`detail`), `ip_address`=VALUES(`ip_address`),
  `created_at`=VALUES(`created_at`);

-- 8. 创建一条空的演示会话。现场提问后，rag_message和引用表会由真实RAG流程写入。
INSERT INTO `rag_conversation` (`id`, `user_id`, `title`, `created_at`, `updated_at`) VALUES
  (900001, 900002, 'RAG课堂演示', NOW(), NOW())
ON DUPLICATE KEY UPDATE
  `user_id`=VALUES(`user_id`), `title`=VALUES(`title`), `updated_at`=NOW();

-- 不直接INSERT knowledge_document、knowledge_chunk或rag_message_reference。
-- 原因：这些表必须和磁盘原文件、Chroma向量保持一致。请在管理端上传“演示数据/RAG知识文件”
-- 中的TXT并启用；系统会自动创建知识文档、分块、向量，现场问答会自动写入消息与引用。

COMMIT;

-- 导入后快速检查各类演示数据。
SELECT 'users' AS item, COUNT(*) AS count FROM `user` WHERE id BETWEEN 900001 AND 900006
UNION ALL SELECT 'doctor_profiles', COUNT(*) FROM `doctor_profile` WHERE id BETWEEN 900001 AND 900002
UNION ALL SELECT 'family_relations', COUNT(*) FROM `family_relation` WHERE id BETWEEN 900001 AND 900002
UNION ALL SELECT 'doctor_relations', COUNT(*) FROM `doctor_patient_relation` WHERE id BETWEEN 900001 AND 900002
UNION ALL SELECT 'medicines', COUNT(*) FROM `medicine` WHERE id BETWEEN 900001 AND 900005
UNION ALL SELECT 'plans', COUNT(*) FROM `medication_plan` WHERE id BETWEEN 900001 AND 900003
UNION ALL SELECT 'medication_times', COUNT(*) FROM `medication_time` WHERE id BETWEEN 900001 AND 900004
UNION ALL SELECT 'tasks', COUNT(*) FROM `medication_task` WHERE id BETWEEN 900001 AND 900005
UNION ALL SELECT 'records', COUNT(*) FROM `medication_record` WHERE id BETWEEN 900001 AND 900004
UNION ALL SELECT 'notifications', COUNT(*) FROM `notification` WHERE id BETWEEN 900001 AND 900005
UNION ALL SELECT 'guidance', COUNT(*) FROM `doctor_guidance` WHERE id=900001
UNION ALL SELECT 'operation_logs', COUNT(*) FROM `operation_log` WHERE id BETWEEN 900001 AND 900002
UNION ALL SELECT 'rag_conversations', COUNT(*) FROM `rag_conversation` WHERE id=900001;
