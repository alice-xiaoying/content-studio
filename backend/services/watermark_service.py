"""
自动水印检测 + LaMa 去水印（保守策略，只检测文字特征）
"""
import cv2
import numpy as np
from pathlib import Path
import httpx
import uuid
import asyncio
import shutil
import os

from config import UPLOAD_DIR as CONFIG_UPLOAD_DIR, COMFYUI_DIR

COMFYUI_URL = "http://127.0.0.1:8188"
COMFY_INPUT = COMFYUI_DIR / "input" if COMFYUI_DIR else Path(__file__).parent.parent.parent / "ComfyUI" / "input"
UPLOAD_DIR = Path(CONFIG_UPLOAD_DIR)


def detect_watermark_mask(image_path: str) -> str:
    """
    保守检测：只找文字风格的水印，忽略自然纹理
    """
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Cannot read image: {image_path}")

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 仅在上半部和四角检测（水印通常不在底部正中间）
    detect_mask = np.zeros((h, w), dtype=np.uint8)
    # 上半部 + 四角：覆盖大部分水印常见位置
    detect_mask[:h*2//3, :] = 255  # 上半 2/3
    detect_mask[h*2//3:, :w//4] = 255  # 左下角
    detect_mask[h*2//3:, w*3//4:] = 255  # 右下角

    # 混合检测：自适应阈值 + Sobel 边缘，or 关系（任一满足即可）
    # 自适应阈值（检测局部高对比度区域）
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                    cv2.THRESH_BINARY, 31, 5)
    binary = cv2.bitwise_not(binary)  # 白底黑字 → 黑底白字
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))

    # Sobel 边缘
    sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    sobel = np.sqrt(sobel_x**2 + sobel_y**2)
    sobel = np.uint8(np.clip(sobel, 0, 255))
    _, edges = cv2.threshold(sobel, 60, 255, cv2.THRESH_BINARY)

    # 合并（or）：高对比度区域或强边缘都可能是水印
    combined = cv2.bitwise_or(binary, edges)

    # 连通域分析
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(combined, connectivity=8)
    mask = np.zeros_like(gray)

    for i in range(1, num_labels):
        x, y, bw, bh, area = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP], stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT], stats[i, cv2.CC_STAT_AREA]

        # 只保留检测区域内的（上半部 + 四角，底部中间不检测）
        cy, cx = y + bh//2, x + bw//2
        if detect_mask[cy, cx] == 0:
            continue

        if area < 80 or area > h * w * 0.12:
            continue
        aspect = max(bw, bh) / (min(bw, bh) + 1)
        if aspect > 10:
            continue

        mask[labels == i] = 255

    # 轻度膨胀让蒙版覆盖完整，但不过度
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=1)
    mask = cv2.medianBlur(mask, 3)

    # 太少就不处理
    if cv2.countNonZero(mask) < 100:
        mask = np.zeros_like(gray)

    mask_path = os.path.join(os.path.dirname(image_path), f"auto_mask_{uuid.uuid4().hex}.png")
    cv2.imwrite(mask_path, mask)
    return mask_path


async def get_comfyui_workflow(image_path: str, mask_path: str) -> str:
    input_dir = COMFY_INPUT
    input_dir.mkdir(parents=True, exist_ok=True)

    img_name = f"aw_{uuid.uuid4().hex}.png"
    mask_name = f"aw_mask_{uuid.uuid4().hex}.png"
    shutil.copy2(image_path, str(input_dir / img_name))
    shutil.copy2(mask_path, str(input_dir / mask_name))

    workflow = {
        "1": {"class_type": "LoadImage", "inputs": {"image": img_name}},
        "2": {"class_type": "LoadImageMask", "inputs": {"image": mask_name, "channel": "red"}},
        "3": {
            "class_type": "SimpleWatermarkRemover",
            "inputs": {"image": ["1", 0], "mask": ["2", 0], "algorithm": "LAMA"},
        },
        "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": "auto_wm", "images": ["3", 0]}},
    }

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow, "client_id": "content-studio"})
        resp.raise_for_status()
        data = resp.json()
        prompt_id = data["prompt_id"]

    filename = None
    for _ in range(60):
        await asyncio.sleep(2)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(f"{COMFYUI_URL}/history/{prompt_id}")
        except Exception:
            continue
            if resp.status_code != 200:
                continue
            history = resp.json()
            if prompt_id in history:
                outputs = history[prompt_id].get("outputs", {})
                for node_id, node_output in outputs.items():
                    for img_data in node_output.get("images", []):
                        filename = img_data.get("filename")
                        break
                if filename:
                    break

    try:
        (input_dir / img_name).unlink(missing_ok=True)
        (input_dir / mask_name).unlink(missing_ok=True)
        os.unlink(mask_path)
    except Exception:
        pass

    if filename:
        output_dir = COMFYUI_DIR / "output" if COMFYUI_DIR else Path(__file__).parent.parent.parent / "ComfyUI" / "output"
        output_path = output_dir / filename
        UPLOAD_DIR.mkdir(exist_ok=True)
        new_name = f"autowm_{uuid.uuid4().hex}.png"
        new_path = UPLOAD_DIR / new_name
        if output_path.exists():
            shutil.copy2(str(output_path), str(new_path))
            return f"/uploads/{new_name}"
        return f"http://127.0.0.1:8188/view?filename={filename}"
    raise Exception("Auto watermark removal timed out")
