# -*- coding: utf-8 -*-
"""AI 统一调用服务（v2）
- 所有文字生成经 chat_deepseek / chat_with_provider
- 生图/修图支持 本地 ComfyUI 与 云端硅基流动，按"功能绑定"优先、旧默认回落
- 绑定解析统一走 services/model_registry（数据在 settings.json）
"""
import asyncio
import os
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


def _is_loopback(url: str) -> bool:
    u = (url or "").lower()
    return any(h in u for h in ("127.0.0.1", "localhost", "[::1]", "0.0.0.0"))


def _client(url: str, timeout=None) -> httpx.AsyncClient:
    """按目标地址建客户端。

    本地推理服务（Ollama / LM Studio / llama.cpp / vLLM）必须 trust_env=False：
    系统里配了 HTTP(S)_PROXY 时，httpx 默认连 127.0.0.1 也走代理 →
    报 "502 upstream connect failed / os error 10061"，看起来像"本地服务没起"。
    云端地址保持默认（有人确实要靠代理访问 api.openai.com）。
    """
    kw = {"trust_env": False} if _is_loopback(url) else {}
    if timeout is not None:
        kw["timeout"] = timeout
    return httpx.AsyncClient(**kw)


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


# 这些失败换个模型再试有可能就好了；其余（模型名写错、参数不合规）换也没用
_RETRIABLE_KINDS = {"Key 无效或被拒", "余额不足", "限流 / 队列已满", "超时", "网络不通", "服务端错误", "网络抖动"}


def _record_usage(function: str, model_id: str, provider: str, ok: bool,
                  ms: int = 0, tokens: int | None = None, err: str | None = None) -> None:
    """调用量落盘（D13）。统计失败绝不影响主流程。"""
    try:
        from services import ai_usage
        ai_usage.record(function=function, model_id=model_id, provider=provider,
                        ok=ok, ms=ms, tokens=tokens, error_kind=err)
    except Exception:
        pass


class AiService:

    # ================= 失败分类（D10）=================
    # 用户看到的每一句失败都必须是"哪一类 + 怎么办"，而不是一坨原始 JSON。
    # 前缀统一为 `[AI 调用失败 · <类>]`，routes/ai.py 的 _CONFIG_NOTICE_PREFIXES
    # 认这个前缀 → 前端节点会显示红字，而不是把它当文章正文（静默失败）。
    FAIL_PREFIX = "[AI 调用失败"

    @staticmethod
    def fail(kind: str, detail: str = "") -> str:
        detail = (detail or "").strip()
        return f"{AiService.FAIL_PREFIX} · {kind}] {detail}".strip()

    @staticmethod
    def classify_http(status: int, body: str = "") -> tuple[str, str]:
        """HTTP 状态 → (类别, 人话建议)。四类主因分开说，别让用户猜。"""
        snippet = (body or "").replace("\n", " ")[:180]
        if status in (401, 403):
            return ("Key 无效或被拒", "检查 API Key 是否抄漏/过期、账户是否已开通该模型；"
                                   "本地服务请确认不需要鉴权时把 Key 留空")
        if status == 402:
            return ("余额不足", "账户欠费或额度用尽，去服务商控制台充值；"
                                "也可以先停用这个模型，让功能回落到别的候选模型")
        if status == 429:
            return ("限流 / 队列已满", "请求太频繁或当前并发已满，等几秒再试；"
                                       "经常出现就在模型面板把优先级/候选模型排一下序")
        if status == 404:
            return ("模型不存在", "模型标识必须与服务端完全一致（大小写、斜杠都算）；"
                                  "点「拉取列表」从服务端读回来，别手抄")
        if status == 400:
            return ("请求被拒（参数不合规）", f"多为模型不支持该参数：{snippet}")
        if 500 <= status < 600:
            return ("服务端错误", f"服务商自己出问题了，稍后重试：{snippet}")
        return (f"HTTP {status}", snippet)

    # ================= 多协议调用 =================

    @staticmethod
    async def _chat_impl(
        provider: str, api_key: str, base_url: str, model_name: str,
        system_prompt: str, user_message: str,
        temperature: float | None = None, timeout: float | None = None,
        params: dict | None = None, meta: dict | None = None,
    ) -> tuple[str, int | None, str | None]:
        """真正发一次请求。返回 (文本, tokens, 失败类别 or None)。

        失败时文本也是**给人看的**（已分类 + 给建议），不再是原始 JSON 一坨。
        `meta`（可选，调用方传个空 dict）：回填 finish_reason 等诊断信息 ——
        第 49 批：装配拿到半截 HTML（finish_reason=length / 输出被截）时要能识别并重试。
        """
        mp = params or {}
        temperature = temperature if temperature is not None else float(mp.get("temperature", 0.7))
        timeout = timeout if timeout is not None else float(mp.get("timeout", 180))
        max_tokens = int(mp.get("max_tokens", 4096) or 4096)
        top_p = mp.get("top_p")
        # 本地推理服务（Ollama/LM Studio/llama.cpp/vLLM）通常不校验 Key；
        # 早期一刀切「没 Key 就不发」，导致本地模型永远走不通。
        if not api_key and not reg.key_optional(provider):
            return ("[未配置 API Key] 请到 设置 →「AI 模型」完善", None, "配置缺失")
        if not model_name:
            return ("[未配置模型标识] 请到 设置 →「AI 模型」完善", None, "配置缺失")
        try:
            if provider == "anthropic":
                base = (base_url or reg.DEFAULT_BASE_URLS["anthropic"]).rstrip("/")
                headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
                payload = {
                    "model": model_name,
                    "max_tokens": max_tokens,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_message}],
                    "temperature": temperature,
                }
                async with _client(base, timeout) as client:
                    resp = await client.post(f"{base}/v1/messages", json=payload, headers=headers)
                    if resp.status_code >= 400:
                        kind, tip = AiService.classify_http(resp.status_code, resp.text)
                        return (AiService.fail(kind, tip), None, kind)
                    data = resp.json()
                    tokens = (data.get("usage") or {}).get("output_tokens")
                    if meta is not None:
                        meta["finish_reason"] = data.get("stop_reason")
                    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                    return (text, tokens, None)
            if provider == "cowagent":
                base = (base_url or reg.DEFAULT_BASE_URLS["cowagent"]).rstrip("/")
                headers = {"Content-Type": "application/json"}
                if api_key:
                    headers["Authorization"] = f"Bearer {api_key}"
                payload = {"message": user_message, "model": model_name}
                async with _client(base, timeout) as client:
                    resp = await client.post(f"{base}/api/chat", json=payload, headers=headers)
                    if resp.status_code >= 400:
                        kind, tip = AiService.classify_http(resp.status_code, resp.text)
                        return (AiService.fail(kind, tip), None, kind)
                    d = resp.json()
                    return (d.get("response") or d.get("text") or str(d)[:200], None, None)
            # OpenAI 兼容（deepseek / openai / siliconflow / 本地 / 自定义 base）
            base = reg.normalize_base(provider, base_url)
            # 本地服务不填 Key 时不发 Authorization（空的 "Bearer " 有些实现会 400）
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            # 第 76 批：视觉输入通道。传 images=[base64 data URI, ...] 时，
            # user content 改成 OpenAI 多模态数组 —— 模型真正"看见"图，
            # 而不是像旧的 analyze_image 那样只收到一句 URL 文字。
            images = params.get("_images") if isinstance(params, dict) else None
            if images:
                parts = [{"type": "text", "text": user_message}]
                for im in images[:6]:
                    src = im if isinstance(im, str) else (im.get("url") or "")
                    if not src:
                        continue
                    if not src.startswith("data:"):
                        # 远端图直接给 URL；本地路径转 data URI（外网取不到本地）
                        if src.startswith("http"):
                            data_uri = src
                        else:
                            import base64 as _b64, mimetypes as _mime
                            p = src.lstrip("/")
                            if not os.path.exists(p):
                                p = os.path.join(os.path.dirname(os.path.dirname(
                                    os.path.abspath(__file__))), src.lstrip("/"))
                            if not os.path.exists(p):
                                continue
                            mime = _mime.guess_type(p)[0] or "image/png"
                            data_uri = ("data:" + mime + ";base64," +
                                        _b64.b64encode(open(p, "rb").read()).decode())
                    else:
                        data_uri = src
                    parts.append({"type": "image_url",
                                  "image_url": {"url": data_uri}})
                user_content = parts
            else:
                user_content = user_message

            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            # 第 77 批 P1：原生 tool calling。只对 OpenAI 兼容分支生效；
            # 本地模型不支持时会 400 → 调用方捕获后降级到 JSON 提示词。
            tools = params.get("_tools") if isinstance(params, dict) else None
            if tools:
                payload["tools"] = tools
                if params.get("_tool_choice"):
                    payload["tool_choice"] = params["_tool_choice"]
            if top_p is not None:
                payload["top_p"] = float(top_p)
            async with _client(base, timeout) as client:
                resp = await client.post(f"{base}/chat/completions", json=payload, headers=headers)
                if resp.status_code >= 400:
                    kind, tip = AiService.classify_http(resp.status_code, resp.text)
                    return (AiService.fail(kind, tip), None, kind)
                data = resp.json()
                tokens = (data.get("usage") or {}).get("total_tokens")
                if meta is not None:
                    meta["finish_reason"] = (((data.get("choices") or [{}])[0] or {}).get("finish_reason"))
                    # 第 53 批：0 字 + finish=length 的真相要看 usage ——
                    # 有些模型（推理型）把 token 全花在 reasoning_content 上，content 直接是空串。
                    meta["usage"] = data.get("usage") or {}
                    _msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
                    meta["reasoning_len"] = len(_msg.get("reasoning_content") or "")
                _msg0 = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
                # 原生工具调用：把 tool_calls 序列化进 meta，调用方按统一格式处理。
                # 没有时维持原样（只返回文本），老调用方零影响。
                _tcs = _msg0.get("tool_calls")
                if _tcs and meta is not None:
                    meta["tool_calls"] = _tcs
                return (_msg0.get("content") or "", tokens, None)
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            # 本地模型最常见故障：服务没启动 / 端口不对。
            # 原文 "All connection attempts failed" 用户看不懂，也不该让人以为是配置面板的问题。
            if reg.is_local(provider):
                return (AiService.fail(
                    "网络不通",
                    f"确认本地服务已启动、端口与 Base URL 一致（当前 {base_url or reg.DEFAULT_BASE_URLS.get(provider, '')}）"),
                    None, "网络不通")
            return (AiService.fail("网络不通", f"检查网络或代理设置：{type(e).__name__}"), None, "网络不通")
        except httpx.ProxyError as e:
            # 代理 502/504 等网关抖动：瞬时故障，退避重试通常能过（同「服务端错误」一类可重试）
            return (AiService.fail("服务端错误", f"代理网关抖动（{type(e).__name__}），稍后重试：{str(e)[:160]}"),
                    None, "服务端错误")
        except httpx.TimeoutException:
            return (AiService.fail("超时", f"模型 {timeout}s 内没回完；长文写作可以调大超时，或换个更快的模型"),
                    None, "超时")
        except httpx.TransportError as e:
            # 连接中途被服务端/代理断开（RemoteProtocolError / ProtocolError 等）：瞬时网络抖动，
            # 退避重试通常能过 —— 否则单次断开就被当成"未知异常"直接返回、工作流节点必挂。
            return (AiService.fail("网络抖动", f"连接中途断开（{type(e).__name__}），稍后重试：{str(e)[:160]}"),
                    None, "网络抖动")
        except Exception as e:
            return (AiService.fail("未知异常", f"{type(e).__name__}: {str(e)[:200]}"), None, f"异常:{type(e).__name__}")

    @staticmethod
    async def chat_with_provider(
        provider: str, api_key: str, base_url: str, model_name: str,
        system_prompt: str, user_message: str,
        temperature: float | None = None, timeout: float | None = None,
        params: dict | None = None, function_name: str = "", model_id: str = "",
    ) -> str:
        """按 provider 协议真实调用（deepseek/openai/siliconflow=OpenAI兼容；anthropic；cowagent 本地）

        参数优先级：**显式传参 > 模型面板里的 parameters > 内置默认**。
        调用方没传（None）时才吃模型配置，避免"面板填 0.7 把写作流程的 0.3 顶掉"。
        """
        import time as _t
        t0 = _t.time()
        text, tokens, err = await AiService._chat_impl(
            provider=provider, api_key=api_key, base_url=base_url, model_name=model_name,
            system_prompt=system_prompt, user_message=user_message,
            temperature=temperature, timeout=timeout, params=params,
        )
        _record_usage(function_name, model_id, provider, err is None,
                      int((_t.time() - t0) * 1000), tokens, err)
        return text

    # ================= 文字生成 =================

    @staticmethod
    async def chat_with_vision(
        system_prompt: str, user_message: str, images: list,
        *, model: str = "", timeout: float = 90,
        function_name: str = "layout_review", meta: dict | None = None,
    ) -> str:
        """真正把图片喂给模型（第 76 批）。

        `images` 里可以是 http URL、本地路径、或 data URI。
        优先用功能绑定 `layout_review` 指定的视觉模型；没绑就用
        TokenPlan 的 qwen-vl（内置候选），失败返回空串，不阻塞主流程。
        """
        # 从候选链里挑**勾了"支持图片输入"**的模型 —— 这是用户说的那个开关。
        # 没勾的话，deepseek-v4.1 这类多模态模型会被当纯文本调用：
        # 图片只能塞成 URL 文字，模型根本看不见（旧的 analyze_image 就是这个 bug）。
        cands = reg.resolve_candidates(function_name)
        # 这个功能还没配过绑定（比如新加的 doc_read）→ 退到"任何勾了支持图片输入
        # 且启用的模型"。以前这里直接空手回去，表现成"模型没返回内容"，
        # 排查时很容易误判成"模型不支持多模态"。
        if not cands:
            cands = [reg._brief(m) for m in reg.list_models()
                     if m.get("supports_vision") and reg._is_enabled(m)]
        usable = [c for c in cands
                  if c.get("supports_vision") and (c.get("api_key") or reg.key_optional(c.get("provider")))]
        bound = usable[0] if usable else None
        if bound:
            provider = bound.get("provider") or "siliconflow"
            key = bound.get("api_key") or ""
            base = bound.get("base_url") or ""
            model_name = model or bound.get("model_name") or bound.get("model_id") or ""
        else:
            # 没勾任何模型时，用已配好 key 的第一条候选 + 显式指定视觉模型名。
            # 这样 dsv4.1 这类本身多模态的模型也能工作，不必非得新加一条配置。
            anyb = next((c for c in cands if c.get("api_key")), None)
            if anyb:
                provider = anyb.get("provider") or "custom"
                key = anyb.get("api_key") or ""
                base = anyb.get("base_url") or ""
                model_name = model or anyb.get("model_name") or ""
            else:
                provider = "siliconflow"
                key = SILICONFLOW_API_KEY
                base = SILICONFLOW_BASE_URL
                model_name = model or "Qwen/Qwen2.5-VL-72B-Instruct"
        if not key or not model_name:
            return ""
        params = {"max_tokens": 2048, "_images": images}
        text, _, err = await AiService._chat_impl(
            provider=provider, api_key=key, base_url=base,
            model_name=model_name, system_prompt=system_prompt,
            user_message=user_message, temperature=0.3,
            timeout=timeout, params=params, meta=meta)
        return "" if err else text

    @staticmethod
    async def chat_deepseek(
        system_prompt: str,
        user_message: str,
        model: str = "",
        temperature: float | None = None,
        timeout: float | None = None,
        function_name: str = "ai_writing",
        deadline: float | None = None,
        extra_params: dict | None = None,
        meta: dict | None = None,
    ) -> str:
        """文字生成统一入口：候选链（默认绑定 → 可回落）> 旧默认(settings/config)

        候选链的意义有两个（D12）：主模型欠费/限流时**自动换下一个**；
        同一服务商建两条模型记录（各带一条 Key）都勾进「可回落」，就是多 Key 轮换。

        ⚠️ 第 49 批（2026-11-08）：`timeout` 只约束 httpx 的**单次读**，模型慢慢吐字
        可以远超它（实测 round2 timeout=90 却跑了 326s）；再叠加候选链/退避重试，
        总耗时会被放大 3~4 倍 —— 这就是装配「超过 240 秒」的真实来源。
        所以新增 `deadline`（time.monotonic() 绝对时刻）：每次尝试用
        `min(timeout, 剩余预算)` 包一层 asyncio.wait_for 硬截断，预算不够就不再重试。
        调用方（装配/工作流）传总预算，绝不会再突破外层硬墙。
        """
        import time as _time
        import asyncio as _asyncio

        def _left() -> float | None:
            if deadline is None:
                return None
            return max(0.0, float(deadline) - _time.monotonic())

        cands = reg.resolve_candidates(function_name)
        # 本地模型（Ollama/LM Studio/…）可以不填 Key，所以不能用 "有 Key" 作为"是否已绑定"的判据
        usable = [c for c in cands if c.get("api_key") or reg.key_optional(c.get("provider") or "")]
        if usable:
            last = ""
            for c in usable:
                # 同一候选最多重试（带退避）：限流/超时/网络抖动是"过几秒再试就过"的瞬时故障，
                # 工作流里"上一个节点刚跑完、这一个立刻发请求"极易踩 DeepSeek 的并发/频率上限
                # （实测：theme 成功、紧接的 write 必报「限流 / 队列已满」）。无退避的瞬时重试只会
                # 立刻再撞同一道墙、且单一绑定没有下一候选可换 → 直接把失败当正文返回。
                # 退避序列 1.5s / 3s / 6s（最多 3 次），累计 ≤ ~10.5s，远小于前端 300s 超时。
                attempts, backoff = 0, 1.5
                while True:
                    left = _left()
                    if left is not None and left < 5:
                        return last or AiService.fail(
                            "超时", "总预算已用完（前几次尝试把时间吃掉了），这次没等到模型回完")
                    # 单次尝试的硬上限：timeout 与剩余预算取小 → 绝不突破调用方给的 deadline
                    cap = left if (left is not None and (timeout is None or left < timeout)) else timeout
                    _t0 = _time.monotonic()
                    try:
                        text, tokens, err = await asyncio.wait_for(
                            AiService._chat_impl(
                                provider=c["provider"], api_key=c["api_key"], base_url=c.get("base_url", ""),
                                model_name=model or c["model_name"],
                                system_prompt=system_prompt, user_message=user_message,
                                temperature=temperature, timeout=cap,
                                params={**(c.get("parameters") or {}), **(extra_params or {})},
                                meta=meta,
                            ),
                            timeout=cap,
                        )
                    except asyncio.TimeoutError:
                        text, tokens, err = AiService.fail("超时", f"{cap:.0f}s 内没回完"), None, "超时"
                    _record_usage(function_name, c.get("id") or "", c["provider"], err is None,
                                  int((_time.monotonic() - _t0) * 1000), tokens, err)
                    if err is None:
                        return text
                    last = text
                    # 非"换一个模型再试可能就好了"的失败（Key 无效/余额不足/绑定错误）→ 立刻返回，别空耗
                    if err not in _RETRIABLE_KINDS:
                        break
                    attempts += 1
                    # 限流是「这个模型此刻队列满」——同一模型重试太多次只是白等，
                    # 尽快换下一个候选更划算（有可靠回落时尤其明显：实测 23s → ~8s）。
                    limit = 2 if err == "限流 / 队列已满" else 3
                    # 超时：同一模型重试只会同样慢 → 最多再试一次（且剩余预算要够），剩下的交给下一个候选
                    if err == "超时":
                        left2 = _left()
                        if attempts >= 1 and (left2 is None or left2 < (cap or 0) * 1.6):
                            break
                    if attempts >= limit:
                        break
                    await asyncio.sleep(min(backoff, max(0.5, (left - 1) if left is not None else backoff)))
                    backoff = min(backoff * 2, 6.0)
                if err is None:
                    return text
            return last
        # 旧默认链路（兼容：settings.json 单 Key / config.py）
        if not _deepseek_key():
            return "[未配置可用的 AI 模型] 请到 设置 →「AI 模型」添加一个模型（本地模型可不填 Key），再到下方「功能绑定」绑定「AI写作」"
        last = ""
        attempts, backoff = 0, 1.5
        while True:
            left = _left()
            if left is not None and left < 5:
                return last or AiService.fail("超时", "总预算已用完，这次没等到模型回完")
            cap = left if (left is not None and (timeout is None or left < timeout)) else timeout
            _t0 = _time.monotonic()
            try:
                text, tokens, err = await asyncio.wait_for(
                    AiService._chat_impl(
                        provider="deepseek", api_key=_deepseek_key(), base_url=_deepseek_base(),
                        model_name=model or _deepseek_model(),
                        system_prompt=system_prompt, user_message=user_message,
                        temperature=temperature, timeout=cap,
                        params=dict(extra_params or {}),
                        meta=meta,
                    ),
                    timeout=cap,
                )
            except asyncio.TimeoutError:
                text, tokens, err = AiService.fail("超时", f"{cap:.0f}s 内没回完"), None, "超时"
            _record_usage(function_name, "(旧默认)", "deepseek", err is None,
                          int((_time.monotonic() - _t0) * 1000), tokens, err)
            if err is None:
                return text
            last = text
            if err not in _RETRIABLE_KINDS:
                return text
            attempts += 1
            if attempts >= 3:
                return text
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 6.0)
        return last

    # ================= 生图 =================

    @staticmethod
    async def generate_image_siliconflow(
        prompt: str, model: str = "", size: str = "", negative_prompt: str = "",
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
            return "[云端生图未配置] 请到 设置 →「AI 模型」添加硅基流动模型，或填写 API Key"
        model_name = model or _siliconflow_image_model()
        if not model_name:
            # 不用固定默认：用户配了什么模型就用什么
            return ("[云端生图未绑定模型] 请到 设置 →「AI 模型」添加并绑定硅基流动生图模型"
                    "（如 Qwen/Qwen-Image / Tongyi-MAI/Z-Image-Turbo），再重新生成")
        base = (base_url or SILICONFLOW_BASE_URL).rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        # D14：生图参数并进模型编辑后，这里必须真的读 parameters，
        # 否则面板上填的尺寸/步数/负面词又变成"存了没人看"的假控件。
        gp = (bound or {}).get("parameters") or {}
        size = size or str(gp.get("image_size") or "") or "1024x1024"
        negative_prompt = negative_prompt or str(gp.get("negative_prompt") or "")
        payload = {"model": model_name, "prompt": prompt, "image_size": size, "batch_size": 1}
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt
        if gp.get("steps"):
            try:
                payload["num_inference_steps"] = max(1, int(gp["steps"]))
            except Exception:
                pass
        if gp.get("cfg"):
            try:
                payload["cfg_scale"] = float(gp["cfg"])
            except Exception:
                pass
        import time as _t
        _t0 = _t.time()
        try:
            async with httpx.AsyncClient(timeout=180) as client:
                resp = await client.post(f"{base}/v1/images/generations", json=payload, headers=headers)
                if resp.status_code >= 400:
                    kind, tip = AiService.classify_http(resp.status_code, resp.text)
                    msg = AiService.fail(kind, "生图：" + tip)
                    _record_usage("image_generation", (bound or {}).get("id") or "", "siliconflow",
                                  False, int((_t.time() - _t0) * 1000), None, kind)
                    return msg
                url = resp.json()["images"][0]["url"]
                _record_usage("image_generation", (bound or {}).get("id") or "", "siliconflow",
                              True, int((_t.time() - _t0) * 1000), None, None)
                return url
        except httpx.TimeoutException:
            _record_usage("image_generation", (bound or {}).get("id") or "", "siliconflow",
                          False, 0, None, "超时")
            return AiService.fail("超时", "生图 180s 内没出图；降低步数或换更快的生图模型")
        except Exception as e:
            _record_usage("image_generation", (bound or {}).get("id") or "", "siliconflow",
                          False, 0, None, f"异常:{type(e).__name__}")
            return AiService.fail("未知异常", f"{type(e).__name__}: {str(e)[:200]}")

    @staticmethod
    async def generate_image_auto(
        prompt: str, method: str = "auto", model: str = "", size: str = "1024x1024", negative_prompt: str = "",
    ) -> str:
        """生图总入口：method > 功能绑定(image_generation) > 自动(本地优先/云端兜底)"""
        bound = reg.resolve_model("image_generation")
        bprov = bound["provider"] if bound else None
        # 面板里配的生图参数（尺寸/负面词/步数）统一在这里取，云端与本地共用一套
        gp = (bound or {}).get("parameters") or {}
        size = size or str(gp.get("image_size") or "") or "1024x1024"
        negative_prompt = negative_prompt or str(gp.get("negative_prompt") or "")

        if bound and bprov not in ("siliconflow", "comfyui", "local"):
            return (f"[绑定错误] 「云端生图」当前绑定的模型是文字模型"
                    f"（{bprov} / {bound.get('model_name', '')}）。请到 设置 →「AI 模型」→「功能绑定」→ 云端生图，"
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
                return "[云端生图已关闭] 请到 设置 →「生图后端」打开云端生图开关，或启动本地 ComfyUI"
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
            return "[云端修图未配置] 请到 设置 →「AI 模型」配置硅基流动 Key"
        model_name = model or ""
        if not model_name:
            # 不用固定默认：用户配了什么模型就用什么
            return ("[AI修图未绑定模型] 请到 设置 →「AI 模型」添加并绑定一个支持修图的硅基模型"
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
                    f"（{bprov} / {bound.get('model_name', '')}）。请到 设置 →「AI 模型」→「功能绑定」→ AI修图，"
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
                return "[云端修图已关闭] 请到 设置 →「生图后端」打开云端开关，或启动本地 ComfyUI"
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
