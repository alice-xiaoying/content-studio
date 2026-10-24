import sys
from pathlib import Path

_venv_site = Path(__file__).parent.parent.parent / ".venv" / "Lib" / "site-packages"
if _venv_site.exists():
    sys.path.insert(0, str(_venv_site))

import httpx
import json
import uuid
import asyncio
from config import UPLOAD_DIR, COMFYUI_DIR, COMFYUI_DEFAULT_MODEL

COMFYUI_URL = "http://127.0.0.1:8188"


def _comfyui_path(*parts) -> Path:
    """Return ComfyUI sub-path; raise if ComfyUI plugin not installed."""
    if COMFYUI_DIR is None:
        raise FileNotFoundError(
            "ComfyUI 未安装。请安装 ComfyUI 插件包，或运行 plugins/ComfyUI/start.bat 进行首次配置。"
        )
    return COMFYUI_DIR.joinpath(*parts)


def _explain_prompt_reject(resp, model_name: str) -> str:
    """把 ComfyUI /prompt 的 400 响应体翻译成可读错误（带 node_errors 详情）。"""
    detail = ""
    try:
        body = resp.json()
        errs = body.get("node_errors") or {}
        parts = []
        for nid, ne in errs.items():
            for e in (ne.get("errors") or []):
                msg = e.get("detail") or e.get("message") or ""
                if msg:
                    parts.append(f"节点{nid}: {msg}")
        if not parts:
            parts.append(str(body.get("error") or body)[:200])
        detail = "; ".join(parts[:3])
    except Exception:
        detail = (resp.text or "")[:200]
    low = detail.lower()
    if "ckpt_name" in low or "not found" in low or model_name.lower() in low:
        return (f"ComfyUI 拒单：找不到 checkpoint「{model_name}」。"
                f"若模型在外置硬盘上，请确认硬盘已接入且路径生效，"
                f"然后重启 ComfyUI 刷新模型列表。（原始信息: {detail}）")
    return f"ComfyUI 拒单（HTTP {resp.status_code}）：{detail}"


class ComfyUIClient:

    @staticmethod
    async def is_available() -> bool:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"{COMFYUI_URL}/system_stats")
                return r.status_code == 200
        except Exception:
            return False

    # ── 动态模型发现 ──────────────────────────────────

    @staticmethod
    def _combo_options(input_defs: dict, key: str) -> list:
        """Extract combo options from a node's /object_info required inputs.

        ComfyUI has shipped two shapes for a combo input over time:
          old: "ckpt_name": [["a.safetensors", "b.safetensors"], {}]
          new: "ckpt_name": ["COMBO", {"options": ["a.safetensors", ...]}]
        Both (plus a bare list) are handled here so the model lists are not empty.
        """
        raw = input_defs.get(key)
        if not isinstance(raw, list) or not raw:
            return []
        first = raw[0]
        if isinstance(first, dict):
            # newer dynamic combo: [{"value": [...], "Count": n}, {...}]
            for k in ("options", "value"):
                v = first.get(k)
                if isinstance(v, list):
                    return [m for m in v if isinstance(m, str)]
            return []
        if isinstance(first, list):
            return [m for m in first if isinstance(m, str)]
        if isinstance(first, str):
            if len(raw) > 1 and isinstance(raw[1], dict):
                opts = raw[1].get("options")
                if isinstance(opts, list):
                    return [m for m in opts if isinstance(m, str)]
            return [m for m in raw if isinstance(m, str) and m.upper() != "COMBO"]
        return []

    @staticmethod
    async def list_checkpoints() -> list[dict]:
        """查询 ComfyUI 可用 checkpoint 模型列表。
        返回: [{"name": "xxx.safetensors", "path": "..."}, ...]
        """
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"{COMFYUI_URL}/object_info")
                if r.status_code != 200:
                    return []
                info = r.json()
                ckpt_loader = info.get("CheckpointLoaderSimple", {})
                input_defs = ckpt_loader.get("input", {}).get("required", {})
                names = ComfyUIClient._combo_options(input_defs, "ckpt_name")
                if names:
                    return [{"name": m, "type": "checkpoint"} for m in names]
                # Fallback: 扫描本地模型目录
                return await ComfyUIClient._scan_local_checkpoints()
        except Exception:
            return await ComfyUIClient._scan_local_checkpoints()

    @staticmethod
    async def list_upscale_models() -> list[dict]:
        """查询 ComfyUI 可用放大模型列表。"""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(f"{COMFYUI_URL}/object_info")
                if r.status_code != 200:
                    return []
                info = r.json()
                upscale_loader = info.get("UpscaleModelLoader", {})
                input_defs = upscale_loader.get("input", {}).get("required", {})
                names = ComfyUIClient._combo_options(input_defs, "model_name")
                return [{"name": m, "type": "upscale"} for m in names]
        except Exception:
            return []

    @staticmethod
    async def _scan_local_checkpoints() -> list[dict]:
        """扫描本地 checkpoint 目录（当 ComfyUI API 不可用时 fallback）。"""
        if COMFYUI_DIR is None:
            return []
        ckpt_dir = _comfyui_path("models", "checkpoints")
        if not ckpt_dir.exists():
            return []
        results = []
        for f in ckpt_dir.iterdir():
            if f.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".pth"):
                results.append({"name": f.name, "type": "checkpoint", "size_mb": round(f.stat().st_size / 1048576, 1)})
        return results

    # ── 模型智能选择 ──────────────────────────────────

    @staticmethod
    async def _resolve_model(preferred: str, model_type: str = "checkpoint") -> str:
        """智能解析模型名：用户指定 > API 发现 > 环境变量 > 默认值。"""
        if preferred:
            return preferred

        # 用户在设置页选的默认 checkpoint（settings.json，真正生效）
        try:
            from routes.settings import get_runtime_setting
            saved = get_runtime_setting("comfyui_default_checkpoint", "")
            if saved:
                return saved
        except Exception:
            pass

        # 尝试从 API 获取第一个可用模型
        try:
            if model_type == "checkpoint":
                models = await ComfyUIClient.list_checkpoints()
            else:
                models = await ComfyUIClient.list_upscale_models()
            if models:
                chosen = models[0]["name"]
                print(f"[ComfyUIClient] Auto-selected model: {chosen} (from {len(models)} available)")
                return chosen
        except Exception:
            pass

        # Fallback 到配置
        if model_type == "checkpoint":
            return COMFYUI_DEFAULT_MODEL
        return "4x_NMKD-Superscale-SP_178000_G.pth"

    @staticmethod
    async def _resolve_checkpoint(preferred: str) -> str:
        """解析 checkpoint 并做预检：模型列表为空时给出可操作错误（外置盘未接等），
        指定模型不在列表时自动改用可用列表第一个，而不是等 ComfyUI 报 400。"""
        model_name = await ComfyUIClient._resolve_model(preferred, "checkpoint")
        try:
            available = [m["name"] for m in (await ComfyUIClient.list_checkpoints() or [])]
        except Exception:
            available = []
        if not available:
            raise RuntimeError(
                "本地 ComfyUI 没有任何可用的底模（checkpoint 列表为空）。"
                "常见原因：模型存放在外置硬盘而硬盘未接入"
                "（检查 ComfyUI\\extra_model_paths.yaml 的盘符），"
                "或硬盘接入后 ComfyUI 需要重启才能刷新模型列表。"
            )
        if model_name not in available:
            print(f"[ComfyUIClient] 指定模型 {model_name!r} 不在可用列表，改用 {available[0]!r}")
            model_name = available[0]
        return model_name

    @staticmethod
    async def generate_image(
        prompt: str,
        model: str = "",
        size: str = "1024x1024",
        negative_prompt: str = "",
    ) -> str:
        width, height = 1024, 1024
        if size and "x" in size:
            parts = size.split("x")
            width, height = int(parts[0]), int(parts[1])

        model_name = await ComfyUIClient._resolve_checkpoint(model or "")
        is_turbo = "turbo" in model_name.lower()
        steps = 4 if is_turbo else 25
        cfg = 2.0 if is_turbo else 7.0
        sampler = "euler"
        scheduler = "normal"

        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": uuid.uuid4().int & (2**32 - 1),
                    "steps": steps,
                    "cfg": cfg,
                    "sampler_name": sampler,
                    "scheduler": scheduler,
                    "denoise": 1,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["5", 0],
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": model_name}},
            "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt or "text, watermark, low quality", "clip": ["4", 1]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "content_studio", "images": ["8", 0]}},
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow, "client_id": "content-studio"})
            if resp.status_code != 200:
                # ComfyUI 的 400 body 里有真正的拒绝原因（模型缺失/节点报错），
                # 不能只 raise_for_status 把它吞成 "Response 400"。
                raise RuntimeError(_explain_prompt_reject(resp, model_name))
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

        if filename:
            import shutil
            if COMFYUI_DIR is None:
                return f"http://127.0.0.1:8188/view?filename={filename}"
            output_path = _comfyui_path("output") / filename
            upload_dir = Path(UPLOAD_DIR)
            upload_dir.mkdir(exist_ok=True)
            new_filename = f"txt2img_{uuid.uuid4().hex}.png"
            new_path = upload_dir / new_filename
            if output_path.exists():
                shutil.copy2(str(output_path), str(new_path))
                return f"/uploads/{new_filename}"
            return f"http://127.0.0.1:8188/view?filename={filename}"
        raise Exception("Image generation timed out or failed")

    @staticmethod
    async def img2img(
        prompt: str,
        input_image_path: str,
        denoise: float = 0.7,
        model: str = "",
        negative_prompt: str = "",
    ) -> str:
        model_name = await ComfyUIClient._resolve_checkpoint(model or "")
        is_turbo = "turbo" in model_name.lower()
        if is_turbo:
            steps, cfg, sampler, scheduler = 6, 1.8, "dpmpp_sde", "karras"
        else:
            steps, cfg, sampler, scheduler = 25, 7.0, "euler", "normal"

        from PIL import Image
        import shutil
        img = Image.open(input_image_path)
        w, h = img.size
        max_dim = 1024
        if w > max_dim or h > max_dim:
            if w > h:
                new_w, new_h = max_dim, int(h * max_dim / w)
            else:
                new_h, new_w = max_dim, int(w * max_dim / h)
            new_w -= new_w % 8
            new_h -= new_h % 8
            img = img.resize((new_w, new_h), Image.LANCZOS)
            img.save(input_image_path, "PNG")
        img.close()

        input_dir = _comfyui_path("input")
        input_dir.mkdir(parents=True, exist_ok=True)
        input_filename = f"input_{uuid.uuid4().hex}.png"
        shutil.copy2(input_image_path, str(input_dir / input_filename))

        workflow = {
            "1": {"class_type": "LoadImage", "inputs": {"image": input_filename}},
            "2": {"class_type": "VAEEncode", "inputs": {"pixels": ["1", 0], "vae": ["4", 2]}},
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": uuid.uuid4().int & (2**32 - 1),
                    "steps": steps, "cfg": cfg,
                    "sampler_name": sampler, "scheduler": scheduler,
                    "denoise": max(0.1, min(1.0, denoise)),
                    "model": ["4", 0], "positive": ["6", 0],
                    "negative": ["7", 0], "latent_image": ["2", 0],
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": model_name}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt or "text, watermark, low quality", "clip": ["4", 1]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "content_studio_img2img", "images": ["8", 0]}},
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
            (input_dir / input_filename).unlink(missing_ok=True)
        except Exception:
            pass

        if filename:
            import shutil
            output_path = _comfyui_path("output") / filename
            upload_dir = Path(UPLOAD_DIR)
            upload_dir.mkdir(exist_ok=True)
            new_filename = f"img2img_{uuid.uuid4().hex}.png"
            new_path = upload_dir / new_filename
            if output_path.exists():
                shutil.copy2(str(output_path), str(new_path))
                return f"/uploads/{new_filename}"
            return f"http://127.0.0.1:8188/view?filename={filename}"
        raise Exception("Image-to-image generation timed out or failed")

    @staticmethod
    async def upscale(input_image_path: str, upscale_model: str = "") -> str:
        import shutil
        model_name = await ComfyUIClient._resolve_model(upscale_model or "", "upscale")
        input_dir = _comfyui_path("input")
        input_dir.mkdir(parents=True, exist_ok=True)
        input_filename = f"upscale_input_{uuid.uuid4().hex}.png"
        shutil.copy2(input_image_path, str(input_dir / input_filename))

        workflow = {
            "1": {"class_type": "LoadImage", "inputs": {"image": input_filename}},
            "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
            "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
            "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": "content_studio_upscale", "images": ["3", 0]}},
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
            (input_dir / input_filename).unlink(missing_ok=True)
        except Exception:
            pass

        if filename:
            output_path = _comfyui_path("output") / filename
            upload_dir = Path(UPLOAD_DIR)
            upload_dir.mkdir(exist_ok=True)
            new_filename = f"upscale_{uuid.uuid4().hex}.png"
            new_path = upload_dir / new_filename
            if output_path.exists():
                shutil.copy2(str(output_path), str(new_path))
                return f"/uploads/{new_filename}"
            return f"http://127.0.0.1:8188/view?filename={filename}"
        raise Exception("Image upscale timed out or failed")

    @staticmethod
    async def inpaint(
        prompt: str, input_image_path: str, mask_image_path: str,
        denoise: float = 0.85, model: str = "", negative_prompt: str = "",
    ) -> str:
        model_name = await ComfyUIClient._resolve_checkpoint(model or "")
        is_turbo = "turbo" in model_name.lower()
        if is_turbo:
            steps, cfg, sampler, scheduler = 6, 1.8, "dpmpp_sde", "karras"
        else:
            steps, cfg, sampler, scheduler = 25, 7.0, "euler", "normal"

        import shutil
        input_dir = _comfyui_path("input")
        input_dir.mkdir(parents=True, exist_ok=True)
        img_filename = f"inpaint_img_{uuid.uuid4().hex}.png"
        mask_filename = f"inpaint_mask_{uuid.uuid4().hex}.png"
        shutil.copy2(input_image_path, str(input_dir / img_filename))
        shutil.copy2(mask_image_path, str(input_dir / mask_filename))

        workflow = {
            "1": {"class_type": "LoadImage", "inputs": {"image": img_filename}},
            "2": {"class_type": "LoadImageMask", "inputs": {"image": mask_filename, "channel": "red"}},
            "3": {"class_type": "LaMaInpaint", "inputs": {"image": ["1", 0], "mask": ["2", 0]}},
            "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": "content_studio_inpaint", "images": ["3", 0]}},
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
            (input_dir / img_filename).unlink(missing_ok=True)
            (input_dir / mask_filename).unlink(missing_ok=True)
        except Exception:
            pass

        if filename:
            output_path = _comfyui_path("output") / filename
            upload_dir = Path(UPLOAD_DIR)
            upload_dir.mkdir(exist_ok=True)
            new_filename = f"inpaint_{uuid.uuid4().hex}.png"
            new_path = upload_dir / new_filename
            if output_path.exists():
                shutil.copy2(str(output_path), str(new_path))
                return f"/uploads/{new_filename}"
            return f"http://127.0.0.1:8188/view?filename={filename}"
        raise Exception("Inpainting timed out or failed")
