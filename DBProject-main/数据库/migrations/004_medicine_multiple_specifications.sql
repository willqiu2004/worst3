-- 同一种药品可有多个规格，但同名、同规格只能保留一条。
-- 执行前如已有重复数据，请先人工合并重复的 (name, specification) 记录。
ALTER TABLE medicine
  ADD UNIQUE KEY uk_medicine_name_specification (name, specification);
