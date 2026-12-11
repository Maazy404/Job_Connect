import base64
import binascii
import mimetypes
import re

from .errors import ValidationError

MAX_UPLOAD_SIZE = 5 * 1024 * 1024
ALLOWED_TYPES = {
    "image/png", "image/jpeg", "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/zip", "application/x-zip-compressed",
}


def validate_attachment(item, image_only=False):
    if not isinstance(item, dict):
        raise ValidationError("Invalid attachment.")
    name = str(item.get("name") or item.get("fileName") or "upload").strip()
    mime_type = str(item.get("mimeType") or mimetypes.guess_type(name)[0] or "").lower()
    allowed = {"image/png", "image/jpeg"} if image_only else ALLOWED_TYPES
    if mime_type not in allowed:
        raise ValidationError("Allowed files: PNG, JPG, PDF, DOCX, and ZIP.")
    data_url = item.get("dataUrl") or item.get("fileDataUrl")
    if not data_url or "," not in data_url or not data_url.startswith("data:"):
        raise ValidationError("The uploaded file data is invalid.")
    declared_type = re.match(r"data:([^;,]+);base64,", data_url)
    if not declared_type or declared_type.group(1).lower() != mime_type:
        raise ValidationError("The file content type does not match the selected file.")
    try:
        decoded = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValidationError("The uploaded file data is invalid.") from exc
    if not decoded or len(decoded) > MAX_UPLOAD_SIZE:
        raise ValidationError("Each file must be smaller than 5 MB.")
    declared_size = item.get("size")
    if declared_size is not None:
        try:
            size = int(declared_size)
        except (TypeError, ValueError) as exc:
            raise ValidationError("The uploaded file size is invalid.") from exc
        if size != len(decoded):
            raise ValidationError("The uploaded file size does not match its data.")
    return {"name": name, "size": len(decoded), "mimeType": mime_type, "dataUrl": data_url}
