import hashlib
import io
import re
import uuid
from pathlib import Path

from flask import current_app
from PIL import Image, UnidentifiedImageError

from .utils import APIError


ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
LICENSE_PATTERNS = (
    re.compile(r"(?:执业证书编码|执业证号|证书编号)\s*[:：]?\s*([A-Za-z0-9]{8,32})"),
    re.compile(r"\b(\d{15,27})\b"),
)
INSTITUTION_PATTERN = re.compile(r"(?:执业地点|执业机构|工作单位|机构名称)\s*[:：]?\s*([^\n]{2,60})")


def _read_image(file_storage):
    if not file_storage or not file_storage.filename:
        raise APIError("请上传医生执业证书或医疗机构营业执照")
    original_name = Path(str(file_storage.filename)).name
    extension = Path(original_name).suffix.lower().lstrip(".")
    if extension not in ALLOWED_EXTENSIONS:
        raise APIError("资质图片仅支持 JPG、PNG 或 WEBP")
    max_bytes = current_app.config["DOCTOR_CREDENTIAL_MAX_FILE_SIZE_MB"] * 1024 * 1024
    content = file_storage.stream.read(max_bytes + 1)
    if not content:
        raise APIError("资质图片不能为空")
    if len(content) > max_bytes:
        raise APIError(f"资质图片不能超过 {current_app.config['DOCTOR_CREDENTIAL_MAX_FILE_SIZE_MB']} MB")
    try:
        image = Image.open(io.BytesIO(content))
        image.verify()
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise APIError("上传内容不是有效图片") from exc
    if image.width < 500 or image.height < 300:
        raise APIError("资质图片分辨率过低，请上传清晰原图")
    return original_name, extension, content, image


def inspect_credential(file_storage):
    original_name, extension, content, image = _read_image(file_storage)
    try:
        import pytesseract
        text = pytesseract.image_to_string(image, lang=current_app.config["DOCTOR_OCR_LANG"], config="--psm 6").strip()
    except Exception as exc:
        current_app.logger.warning("医生资质 OCR 调用失败: %s", exc)
        raise APIError("图像文字识别服务暂不可用，请联系管理员检查 Tesseract OCR 配置", code="service_unavailable", status=503) from exc
    if len(text) < 12:
        raise APIError("未识别到足够的证照文字，请重新拍摄清晰、完整的证件图片")
    compact = text.replace(" ", "")
    license_no = next((match.group(1) for pattern in LICENSE_PATTERNS for match in [pattern.search(compact)] if match), "")
    institution_match = INSTITUTION_PATTERN.search(text)
    return {
        "text": text[:10000], "licenseNo": license_no,
        "institution": institution_match.group(1).strip() if institution_match else "",
        "originalName": original_name, "extension": extension, "content": content,
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def store_credential(inspected):
    base = Path(current_app.config["DOCTOR_CREDENTIAL_UPLOAD_DIRECTORY"]).resolve()
    base.mkdir(parents=True, exist_ok=True)
    target = (base / f"{uuid.uuid4().hex}.{inspected['extension']}").resolve()
    if target.parent != base:
        raise APIError("资质文件保存路径无效")
    target.write_bytes(inspected["content"])
    return str(target)
