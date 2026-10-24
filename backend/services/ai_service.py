# -*- coding: utf-8 -*-
"""AI 统一调用服务（v2）
- 所有文字生成经 chat_deepseek / chat_with_provider
- 生图/修图支持 本地 ComfyUI 与 云端硅基流动，按"功能绑定"优先、旧默认回落
- 绑定解析统一走 services/model_registry（数据在 settings.json）
"""
import httpx
from config import (
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL,
    SILICONFLOW_API_KEY, SILICONFLOW_BASE_URL, SILICONFLOW_IMAGE_MODEL,
)
from services.comfyui_client import ComfyUIClient
from services import model_registry as reg
from routes.settings import get_runtime_setting, _load as _settings_load


def _deepseek_key():
    return get_runtime_setting('deepseek_key') or DEEPSEEK_API_KEY


def self_base_url() -> str:
    """本机自访问基址（休整批 F1）。

    原先 4 处硬编码 `http://127.0.0.1:8000` 把 `/uploads/...` 拼成完整 URL 让
    httpx 自拍取图——发布包跑 8000 时碰巧正确，但开发侧实际跑 8010 时
    （pitfalls:576「老 8000 已弃用」）会拼到没有服务的端口，云端修图/AI 分析
    取图静默失败。改为读 main.py UpdateRuntimeMiddleware 用 ASGI
    scope['server'] 校准的真实端口（每个请求进端点前已校正），快照未就绪时
    兜底 8000（发布包端口，行为不变）。
    """
    try:
        from app_updater import read_runtime
        rt = read_runtime() or {}
        port = int(rt.get("port") or 0)
        if port:
            return f"http://127.0.0.1:{port}"
    except Exception:
        pass
    return "http://127.0.0.1:8000"


def _deepseek_model():
    return get_runtime_setting('model') or DEEPSEEK_MODEL


def _siliconflow_key():
    return get_runtime_setting('siliconflow_key') or SILICONFLOW_API_KEY


def _siliconflow_image_model():
    # 只用用户配置的模型；config.py 的固定值不再充当默认（用配什么就用什么）
    return get_runtime_setting('siliconflow_image_model') or ""


def _deepseek_base():
    return get_runtime_setting('base_url') or DEEPSEEK_BASE_URL


def _siliconflow_enabled() -> bool:
    """云端生图总开关（设置页可关；未配置时默认开启，无 Key 则提示配置）"""
    v = _settings_load().get('siliconflow_enabled')
    if v is None:
        return True
    if isinstance(v, bool):
        return v
    return str(v).lower() in ('true', '1', 'yes')


def _pick_siliconflow_model() -> dict or None:
    """用户已添加但未绑定默认时：取任一已启用的硅基流动模型（含其 Key）"""
    try:
        for m in reg.list_models():
            if m.get('provider') == 'siliconflow' and m.get('enabled', True) and m.get('api_key'):
                return m
    except Exception:
        pass
    return None


class AiService:

    # ================= 多协议调用 =================

    @staticmethod
    async def chat_with_provider(
        provider: str, api_key: str, base_url: str, model_name: str,
        system_prompt: str, user_message: str,
        temperature: float = 0.7, timeout: float = 180,
    ) -> str:
        """按 provider 协议真实调用（deepseek/openai/siliconflow=OpenAI兼容；anthropic；cowagent 本地）"""
        if not api_key:
            return "[未配置 API Key] 请到 设置 → 云端AI模型 完善"
        if not model_name:
            return "[未配置模型标识] 请到 设置 → 云端AI模型 完善"
        try:
            if provider == "anthropic":
                base = (base_url or reg.DEFAULT_BASE_URLS["anthropic"]).rstrip("/")
                headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
                payload = {
                    "model": model_name,
                    "max_tokens": 4096,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_message}],
                    "temperature": temperature,
                }
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(f"{base}/v1/messages", json=payload, headers=headers)
                    if resp.status_code == 400:
                        return f"[Anthropic API 错误 400] {resp.text[:200]}"
                    resp.raise_for_status()
                    data = resp.json()
                    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            if provider == "cowagent":
                base = (base_url or reg.DEFAULT_BASE_URLS["cowagent"]).rstrip("/")
                headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                payload = {"message": user_message, "model": model_name}
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(f"{base}/api/chat", json=payload, headers=headers)
                    resp.raise_for_status()
                    return resp.json().get("response") or resp.json().get("text") or str(resp.json())[:200]
            # OpenAI 兼容（deepseek / openai / siliconflow / 自定义 base）
            base = reg.normalize_base(provider, base_url)
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "temperature": temperature,
            }
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{base}/chat/completions", json=payload, headers=headers)
                if resp.status_code == 400:
                    return f"[{provider} API 错误 400] {resp.text[:200]}"
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            return f"[{provider} 请求失败 {e.response.status_code}] {e.response.text[:200]}"
        except Exception as e:
            return f"[{provider} 调用异常] {type(e).__name__}: {str(e)[:200]}"

    # ================= 文字生成 =================

    @staticmethod
    async def chat_deepseek(
        system_prompt: str,
        user_message: str,
        model: str = "",
        temperature: float = 0.7,
        timeout: float = 180,
        function_name: str = "ai_writing",
    ) -> str:
        """文字生成统一入口：绑定模型 > 旧默认(settings/config)"""
        bound = reg.resolve_model(function_name)
        if bound and bound.get("api_key"):
            return await AiService.chat_with_provider(
                provider=bound["provider"], api_key=bound["api_key"], base_url=bound.get("base_url", ""),
                model_name=model or bound["model_name"],
                system_prompt=system_prompt, user_message=user_message,
                temperature=temperature, timeout=timeout,
            )
        # 旧默认链路（兼容：settings.json 单 Key / config.py）
        if not _deepseek_key():
            return "[请先配置 API Key：设置 → AI 接口]"
        model_name = model or _deepseek_model()
        headers = {"Authorization": f"Bearer {_deepseek_key()}", "Content-Type": "application/json"}
        payload = {
            "model": model_name,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}],
            "temperature": temperature,
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(f"{_deepseek_base()}/v1/chat/completions", json=payload, headers=headers)
            if resp.status_code == 400:
                return f"[DeepSeek API 错误 400] {resp.text[:200]}"
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    # ================= 生图 =================

    @staticmethod
    async def generate_image_siliconflow(
        prompt: str, model: str = "", size: str = "1024x1024", negative_prompt: str = "",
        api_key: str = "", base_url: str = "",
    ) -> str:
        """硅基流动云端生图。api_key/base_url 为空时自动取：绑定 > settings > config"""
        bound = reg.resolve_model("image_generation")
        if not api_key:
            if bound and bound["provider"] == "siliconflow":
                api_key = bound.get("api_key", "")
                base_url = bound.get("base_url", "") or base_url
                model = model or bound.get("model_name", "")
            else:
                # 没绑默认：自动使用用户添加的任一硅基模型（含其 Key），符合直觉
                fallback = _pick_siliconflow_model()
                if fallback:
                    api_key = fallback.get("api_key", "")
                    base_url = fallback.get("base_url", "") or base_url
                    model = model or fallback.get("model_name", "")
            api_key = api_key or _siliconflow_key()
        if not api_key:
            return "[云端生图未配置] 请到 设置 → 云端AI模型 添加硅基流动模型，或填写 API Key"
        model_name = model or _siliconflow_image_model()
        if not model_name:
            # 不用固定默认：用户配了什么模型就用什么
            return ("[云端生图未绑定模型] 请到 设置 → 云端AI模型 添加并绑定硅基流动生图模型"
                    "（如 Qwen/Qwen-Image / Tongyi-MAI/Z-Image-Turbo），再重新生成")
        base = (base_url or SILICONFLOW_BASE_URL).rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {"model": model_name, "prompt": prompt, "image_size": size, "batch_size": 1}
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(f"{base}/v1/images/generations", json=payload, headers=headers)
            if resp.status_code in (400, 401, 402, 403):
                return f"[云端生图失败 {resp.status_code}] {resp.text[:200]}"
            resp.raise_for_status()
            return resp.json()["images"][0]["url"]

    @staticmethod
    async def generate_image_auto(
        prompt: str, method: str = "auto", model: str = "", size: str = "1024x1024", negative_prompt: str = "",
    ) -> str:
        """生图总入口：method > 功能绑定(image_generation) > 自动(本地优先/云端兜底)"""
        bound = reg.resolve_model("image_generation")
        bprov = bound["provider"] if bound else None

        if bound and bprov not in ("siliconflow", "comfyui", "local"):
            return (f"[绑定错误] 「云端生图」当前绑定的模型是文字模型"
                    f"（{bprov} / {bound.get('model_name', '')}）。请到 设置 → 云端AI模型 → 云端生图，"
                    f"改绑硅基流动的生图模型（如 Qwen/Qwen-Image），或启动本地 ComfyUI。")

        eff_method = method
        # 兼容别名：状态接口/前端下拉用 "cloud" 指代云端（硅基流动）生图
        if eff_method == "cloud":
            eff_method = "siliconflow"
        if eff_method == "auto":
            if bprov == "siliconflow":
                eff_method = "siliconflow"
            elif bprov in ("comfyui", "local"):
                eff_method = "comfyui"
            else:
                lm = get_runtime_setting("image_method", "auto")
                if lm in ("comfyui", "siliconflow", "cloud"):
                    eff_method = "comfyui" if lm == "comfyui" else "siliconflow"

        if eff_method in ("comfyui", "auto"):
            if await ComfyUIClient.is_available():
                ckpt = ""
                if bprov in ("comfyui", "local") and bound:
                    ckpt = bound.get("model_name", "")
                return await ComfyUIClient.generate_image(prompt, model or ckpt, size, negative_prompt)
            if eff_method == "comfyui":
                return "[本地 ComfyUI 不可用] 请先启动 ComfyUI 插件，或在设置中改绑云端模型"
        if eff_method in ("siliconflow", "auto"):
            if not _siliconflow_enabled():
                return "[云端生图已关闭] 请到 设置 → 云端生图 开启，或启动本地 ComfyUI"
            return await AiService.generate_image_siliconflow(prompt, model, size, negative_prompt)
        return f"[未知生图方式] {eff_method}"

    # ================= 修图（图生图）=================

    @staticmethod
    async def edit_image_siliconflow(
        prompt: str, image_url: str, model: str = "",
        api_key: str = "", base_url: str = "",
    ) -> str:
        """硅基流动云端图生图（修图）。
        端点 = POST /v1/image/generations（单数 image，带 image 字段，base64 data URI）。
        默认模型：绑定(image_editing) > 绑定(image_generation) > 任一硅基模型 > Qwen/Qwen-Image-Edit。
        """
        bound = reg.resolve_model("image_editing")
        gen_bound = reg.resolve_model("image_generation")
        if not api_key:
            src = None
            if bound and bound["provider"] == "siliconflow":
                src = bound
            elif gen_bound and gen_bound["provider"] == "siliconflow":
                src = gen_bound  # 修图未绑定时沿用生图绑定模型（如 Z-Image 亦支持图生图）
            else:
                src = _pick_siliconflow_model()
            if src:
                api_key = src.get("api_key", "")
                base_url = src.get("base_url", "") or base_url
                model = model or src.get("model_name", "")
            api_key = api_key or _siliconflow_key()
        if not api_key:
            return "[云端修图未配置] 请到 设置 → 云端AI模型 配置硅基流动 Key"
        model_name = model or ""
        if not model_name:
            # 不用固定默认：用户配了什么模型就用什么
            return ("[AI修图未绑定模型] 请到 设置 → 云端AI模型 添加并绑定一个支持修图的硅基模型"
                    "（如 Qwen/Qwen-Image-Edit），再重新生成")
        base = (base_url or SILICONFLOW_BASE_URL).rstrip("/")

        # 图片转 base64 data URI（本地 /uploads 外网不可达，云端必须收得到图）
        import base64 as _b64
        import mimetypes as _mime
        data_uri = image_url
        if not image_url.startswith("data:"):
            full = image_url if image_url.startswith("http") else f"{self_base_url()}{image_url}"
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.get(full)
                resp.raise_for_status()
                b64 = _b64.b64encode(resp.content).decode()
            mime = _mime.guess_type(image_url.split("?")[0])[0] or "image/png"
            data_uri = f"data:{mime};base64,{b64}"

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {"model": model_name, "prompt": prompt, "image": data_uri,
                   "image_size": "1024x1024", "batch_size": 1}
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(f"{base}/v1/image/generations", json=payload, headers=headers)
            if resp.status_code in (400, 401, 402, 403):
                return f"[云端修图失败 {resp.status_code}] {resp.text[:200]}"
            resp.raise_for_status()
            return resp.json()["images"][0]["url"]

    @staticmethod
    async def edit_image_local(
        prompt: str, image_url: str, denoise: float = 0.7, model: str = "", negative_prompt: str = "",
    ) -> str:
        """本地 ComfyUI 图生图"""
        from services.comfyui_client import ComfyUIClient

        if not await ComfyUIClient.is_available():
            return "[ComfyUI 不可用] 请先启动 ComfyUI"

        full_url = image_url
        if full_url.startswith("/"):
            full_url = f"{self_base_url()}{full_url}"

        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(full_url)
                resp.raise_for_status()
                tmp.write(resp.content)
                tmp.close()

            result = await ComfyUIClient.img2img(
                prompt=prompt,
                input_image_path=tmp.name,
                denoise=denoise,
                model=model,
                negative_prompt=negative_prompt,
            )
            return result
        finally:
            import os
            try:
                os.unlink(tmp.name)
            except Exception:
                pass

    @staticmethod
    async def edit_image_auto(
        prompt: str, image_url: str, denoise: float = 0.7, model: str = "", method: str = "auto",
    ) -> str:
        """图生图总入口：method > 功能绑定(image_editing) > 自动(本地优先/云端兜底)"""
        bound = reg.resolve_model("image_editing")
        bprov = bound["provider"] if bound else None

        if bound and bprov not in ("siliconflow", "comfyui", "local"):
            return (f"[绑定错误] 「AI修图」当前绑定的模型是文字模型"
                    f"（{bprov} / {bound.get('model_name', '')}）。请到 设置 → 云端AI模型 → AI修图，"
                    f"改绑支持修图的模型，或启动本地 ComfyUI。")

        eff_method = method
        # 兼容别名：状态接口/前端下拉用 "cloud" 指代云端（硅基流动）修图
        if eff_method == "cloud":
            eff_method = "siliconflow"
        if eff_method == "auto":
            if bprov == "siliconflow":
                eff_method = "siliconflow"
            elif bprov in ("comfyui", "local"):
                eff_method = "comfyui"
            else:
                lm = get_runtime_setting("image_method", "auto")
                if lm in ("comfyui", "siliconflow", "cloud"):
                    eff_method = "comfyui" if lm == "comfyui" else "siliconflow"

        if eff_method in ("comfyui", "auto"):
            try:
                from services.comfyui_client import ComfyUIClient
                if await ComfyUIClient.is_available():
                    ckpt = ""
                    if bprov in ("comfyui", "local") and bound:
                        ckpt = bound.get("model_name", "")
                    return await AiService.edit_image_local(prompt, image_url, denoise, model or ckpt)
            except Exception:
                pass
            if eff_method == "comfyui":
                return "[本地 ComfyUI 不可用] 请先启动 ComfyUI 插件，或在设置中改绑云端模型"
        if eff_method in ("siliconflow", "auto"):
            if not _siliconflow_enabled():
                return "[云端修图已关闭] 请到 设置 开启，或启动本地 ComfyUI"
            return await AiService.edit_image_siliconflow(prompt, image_url, model)
        return f"[未知修图方式] {eff_method}"

    @staticmethod
    async def upscale_image(image_url: str) -> str:
        """本地 ComfyUI 放大图片"""
        from services.comfyui_client import ComfyUIClient

        if not await ComfyUIClient.is_available():
            return "[ComfyUI 不可用] 请先启动 ComfyUI"

        full_url = image_url
        if full_url.startswith("/"):
            full_url = f"{self_base_url()}{full_url}"

        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(full_url)
                resp.raise_for_status()
                tmp.write(resp.content)
                tmp.close()

            result = await ComfyUIClient.upscale(input_image_path=tmp.name)
            return result
        finally:
            import os
            try:
                os.unlink(tmp.name)
            except Exception:
                pass

    @staticmethod
    async def inpaint_image(
        prompt: str, image_url: str, mask_url: str, denoise: float = 0.85,
        model: str = "", negative_prompt: str = "",
    ) -> str:
        """蒙版重绘：只重绘白色蒙版区域"""
        from services.comfyui_client import ComfyUIClient

        if not await ComfyUIClient.is_available():
            return "[ComfyUI 不可用] 请先启动 ComfyUI"

        import tempfile

        def fix_url(url):
            if url.startswith("/"):
                return f"{self_base_url()}{url}"
            return url

        tmp_img = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_mask = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(fix_url(image_url))
                resp.raise_for_status()
                tmp_img.write(resp.content)
                tmp_img.close()

                resp = await client.get(fix_url(mask_url))
                resp.raise_for_status()
                tmp_mask.write(resp.content)
                tmp_mask.close()

            result = await ComfyUIClient.inpaint(
                prompt=prompt,
                input_image_path=tmp_img.name,
                mask_image_path=tmp_mask.name,
                denoise=denoise,
                model=model,
                negative_prompt=negative_prompt,
            )
            return result
        finally:
            import os
            for p in [tmp_img.name, tmp_mask.name]:
                try:
                    os.unlink(p)
                except Exception:
                    pass

    # ================= 图片理解 / 筛选 =================

    @staticmethod
    async def analyze_image(image_url: str, question: str = "请描述这张图片的内容，并给出适合的标签") -> str:
        return await AiService.chat_deepseek(
            system_prompt="你是一个图片分析助手。请用中文简要描述图片内容，并给出3-5个关键词标签。",
            user_message=f"图片地址：{image_url}\n\n问题：{question}",
            function_name="ai_analysis",
        )

    @staticmethod
    async def filter_images(images: list[dict], criteria: str) -> list[dict]:
        img_list_str = "\n".join(
            f"- ID: {img['id']} | 文件名: {img['filename']} | 描述: {img.get('description', '')}"
            for img in images
        )
        prompt = f"""根据以下条件筛选图片：{criteria}
可用的图片列表：
{img_list_str}
请返回满足条件的图片 ID 列表（JSON 格式），如：{{"selected_ids": [1, 3, 5]}}"""

        result = await AiService.chat_deepseek(
            system_prompt="你是图片筛选助手。返回严格的 JSON 格式。",
            user_message=prompt,
            function_name="ai_analysis",
        )
        import json, re
        match = re.search(r"\{.*\}", result, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                selected = [img for img in images if img["id"] in data.get("selected_ids", [])]
                return selected
            except json.JSONDecodeError:
                pass
        return images
