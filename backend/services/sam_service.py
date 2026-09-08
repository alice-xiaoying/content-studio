"""
SAM2 交互式分割服务
支持：点击（正/负样本）、画框、涂抹 → 精确分割
支持实时交互：缓存图片编码，第二次起只需~50ms
"""
import os
import io
import base64
import hashlib
import logging
import threading
from typing import Optional

import numpy as np
from PIL import Image
import torch

logger = logging.getLogger(__name__)

# 全局模型单例 + 锁
_model_lock = threading.Lock()
_model = None
_predictor = None

# 图片编码缓存（避免重复计算昂贵的 Image Encoder）
_embed_cache: dict[str, dict] = {}
_embed_cache_lock = threading.Lock()
_MAX_CACHE_ENTRIES = 3  # 最多缓存 3 张图片的编码

# ---------------------------------------------------------------------------
# 模型配置
# ---------------------------------------------------------------------------
SAM2_CONFIG = "sam2_hiera_b+"
SAM2_CHECKPOINT = os.path.join(
    os.path.dirname(__file__), "..", "models", "sam", "sam2_hiera_base_plus.pt"
)


def get_model():
    """懒加载 SAM2 模型（线程安全单例）"""
    global _model, _predictor
    if _model is not None:
        return _model, _predictor

    with _model_lock:
        if _model is not None:
            return _model, _predictor

        logger.info("🚀 首次加载 SAM2 模型...")

        from omegaconf import OmegaConf
        from hydra.utils import instantiate

        pkg_dir = os.path.dirname(__import__("sam2").__path__[0])
        cfg_path = os.path.join(pkg_dir, "sam2", "configs", "sam2", "sam2_hiera_b+.yaml")
        cfg = OmegaConf.load(cfg_path)
        OmegaConf.resolve(cfg)

        model = instantiate(cfg.model, _recursive_=True)

        ckpt_path = os.path.abspath(SAM2_CHECKPOINT)
        sd = torch.load(ckpt_path, map_location="cpu", weights_only=True)["model"]
        missing, unexpected = model.load_state_dict(sd, strict=False)
        if missing:
            logger.warning(f"Missing keys: {missing}")
        if unexpected:
            logger.warning(f"Unexpected keys: {unexpected}")

        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = model.to(device)
        model.eval()
        logger.info(f"✅ SAM2 模型加载完成 (device={device}, params={sum(p.numel() for p in model.parameters())/1e6:.1f}M)")

        _model = model

        from sam2.sam2_image_predictor import SAM2ImagePredictor
        _predictor = SAM2ImagePredictor(model, mask_threshold=0.0)

        return _model, _predictor


def _image_hash(image_url: str, image: np.ndarray) -> str:
    """根据图片内容生成哈希，用于缓存key"""
    h = hashlib.md5(image.tobytes()).hexdigest()[:12]
    return f"{image_url.split('/')[-1]}_{h}"


def get_predictor_with_image(image_url: str, image: np.ndarray):
    """
    获取已设置图片的 Predictor（缓存图片编码，避免重复编码）
    
    首次调用：编码图片（~2s GPU）
    后续调用：直接复用缓存（~0ms）
    """
    model, predictor = get_model()

    img_key = _image_hash(image_url, image)

    # 检查缓存
    with _embed_cache_lock:
        if img_key in _embed_cache:
            cached = _embed_cache[img_key]
            # 恢复缓存的特征到 predictor
            predictor._features = cached["features"]
            predictor._orig_hw = cached["orig_hw"]
            predictor._is_image_set = True
            logger.debug(f"🔁 复用图片编码缓存: {img_key}")
            return predictor

    # 首次编码
    predictor.set_image(image)
    
    # 缓存
    with _embed_cache_lock:
        if len(_embed_cache) >= _MAX_CACHE_ENTRIES:
            # 移除最早的一个
            oldest = next(iter(_embed_cache))
            del _embed_cache[oldest]
        _embed_cache[img_key] = {
            "features": predictor._features,
            "orig_hw": predictor._orig_hw,
        }
    
    logger.info(f"📸 图片编码完成并缓存: {img_key}")
    return predictor


def clear_embed_cache():
    """清除图片编码缓存"""
    global _embed_cache
    with _embed_cache_lock:
        _embed_cache = {}
    logger.info("🧹 图片编码缓存已清除")


# ---------------------------------------------------------------------------
# 分割函数
# ---------------------------------------------------------------------------

def segment_and_overlay(
    image: np.ndarray,
    image_url: str,
    points: list[list[float]],
    labels: list[int],
    box: Optional[list[float]] = None,
    multimask: bool = True,
) -> dict:
    """
    实时交互分割：缓存图片编码，每次只跑 decoder
    
    返回:
        overlay_data_url: 半透明叠加层的 data URL
        mask_data_url: 二值 mask 的 data URL
        score: 置信度
        all_scores: 所有候选分数
    """
    predictor = get_predictor_with_image(image_url, image)

    # 准备 prompts
    point_coords = np.array(points, dtype=np.float32) if points else None
    point_labels = np.array(labels, dtype=np.int32) if labels else None
    box_np = np.array(box, dtype=np.float32) if box else None

    masks, scores, logits = predictor.predict(
        point_coords=point_coords,
        point_labels=point_labels,
        box=box_np,
        multimask_output=multimask,
    )

    best_idx = int(np.argmax(scores))
    best_mask = masks[best_idx]
    best_score = float(scores[best_idx])

    h, w = image.shape[:2]

    # 生成半透明绿色叠加层（前景区域）
    overlay = np.zeros((h, w, 4), dtype=np.uint8)
    overlay[best_mask > 0] = [0, 200, 50, 120]  # 半透明绿

    overlay_pil = Image.fromarray(overlay, "RGBA")
    buf = io.BytesIO()
    overlay_pil.save(buf, format="PNG")
    overlay_b64 = base64.b64encode(buf.getvalue()).decode()
    overlay_durl = f"data:image/png;base64,{overlay_b64}"

    # 生成二值 mask
    mask_img = ((best_mask > 0).astype(np.uint8)) * 255
    mask_pil = Image.fromarray(mask_img, "L")
    buf = io.BytesIO()
    mask_pil.save(buf, format="PNG")
    mask_b64 = base64.b64encode(buf.getvalue()).decode()
    mask_durl = f"data:image/png;base64,{mask_b64}"

    # 生成抠图结果（透明背景 RGBA）
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, :3] = image
    rgba[:, :, 3] = (best_mask > 0).astype(np.uint8) * 255
    result_pil = Image.fromarray(rgba, "RGBA")
    buf = io.BytesIO()
    result_pil.save(buf, format="PNG")
    result_b64 = base64.b64encode(buf.getvalue()).decode()
    result_durl = f"data:image/png;base64,{result_b64}"

    return {
        "overlay": overlay_durl,
        "mask": mask_durl,
        "result": result_durl,
        "score": best_score,
        "all_scores": [float(s) for s in scores],
    }


# ---------------------------------------------------------------------------
# 旧接口（保持兼容）
# ---------------------------------------------------------------------------

def segment_with_points(image, points, labels, multimask=True):
    """兼容旧接口"""
    # 直接使用 predictor 的公共方法
    _, predictor = get_model()
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    # 需要重新设置 image，因为没有缓存
    pred = SAM2ImagePredictor(_model, mask_threshold=0.0)
    pred.set_image(image)
    point_coords = np.array(points, dtype=np.float32)
    point_labels = np.array(labels, dtype=np.int32)
    masks, scores, logits = pred.predict(
        point_coords=point_coords,
        point_labels=point_labels,
        multimask_output=multimask,
    )
    return masks, scores, logits


def segment_with_box(image, box, multimask=False):
    """兼容旧接口"""
    _, predictor = get_model()
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    pred = SAM2ImagePredictor(_model, mask_threshold=0.0)
    pred.set_image(image)
    box_np = np.array(box, dtype=np.float32)
    masks, scores, logits = pred.predict(
        box=box_np,
        multimask_output=multimask,
    )
    return masks, scores, logits


def segment_with_points_and_box(image, points, labels, box, multimask=False):
    """兼容旧接口"""
    _, predictor = get_model()
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    pred = SAM2ImagePredictor(_model, mask_threshold=0.0)
    pred.set_image(image)
    point_coords = np.array(points, dtype=np.float32)
    point_labels = np.array(labels, dtype=np.int32)
    box_np = np.array(box, dtype=np.float32)
    masks, scores, logits = pred.predict(
        point_coords=point_coords,
        point_labels=point_labels,
        box=box_np,
        multimask_output=multimask,
    )
    return masks, scores, logits


def apply_mask(image, mask):
    """兼容旧接口"""
    if len(mask.shape) == 3:
        mask = mask[0]
    binary = (mask > 0).astype(np.uint8) * 255
    h, w = image.shape[:2]
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, :3] = image
    rgba[:, :, 3] = binary
    return rgba


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    get_model()
