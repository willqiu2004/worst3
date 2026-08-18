-- 二维码/追溯码可能是完整 URL，扩展原条码字段长度。
ALTER TABLE medicine
  MODIFY COLUMN barcode VARCHAR(255) DEFAULT NULL COMMENT '商品条码、二维码内容或药品追溯码';
