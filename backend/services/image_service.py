import os
import uuid
from pathlib import Path
from config import UPLOAD_DIR, ALLOWED_EXTENSIONS, MAX_IMAGE_SIZE_MB


class ImageService:

    @staticmethod
    def save_upload(file_bytes: bytes, original_name: str) -> dict:
        """保存上传的图片文件，返回文件信息"""
        ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else "png"
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"不支持的文件格式: {ext}")

        filename = f"{uuid.uuid4().hex}.{ext}"
        upload_path = Path(UPLOAD_DIR)
        upload_path.mkdir(exist_ok=True)

        filepath = upload_path / filename
        filepath.write_bytes(file_bytes)

        file_size = len(file_bytes)
        if file_size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
            filepath.unlink()
            raise ValueError(f"文件过大，最大 {MAX_IMAGE_SIZE_MB}MB")

        from PIL import Image as PILImage
        try:
            img = PILImage.open(filepath)
            width, height = img.size
        except Exception:
            width, height = 0, 0

        return {
            "filename": filename,
            "original_name": original_name,
            "filepath": f"uploads/{filename}",
            "file_size": file_size,
            "width": width,
            "height": height,
            "mime_type": f"image/{ext}",
        }

    @staticmethod
    def delete_file(filepath: str):
        """删除文件"""
        p = Path(UPLOAD_DIR) / Path(filepath).name
        if p.exists():
            p.unlink()
