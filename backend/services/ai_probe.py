# -*- coding: utf-8 -*-
"""AI 提供商探测（给「模型配置面板」用）

面板需要三件事，且都要**结构化**结果（不能只回一句"失败"）：

  1. 列出该 Key 能用的模型      `list_models()`
  2. 用最小请求验证 Key/模型     `verify()`
  3. 把失败原因翻译成可操作的提示 `explain()`

为什么不用 AiService.chat_with_provider：
它把异常都吞成 `"[...]"` 字符串，面板拿不到 HTTP 状态码，
用户看到"调用失败"却不知道是 401 还是 429 还是模型名不存在。
这里直接打，保留 status / body 片段。
"""

from __future__ import annotations

import time

import httpx

from services.model_registry import DEFAULT_BASE_URLS, key_optional

TIMEOUT = httpx.Timeout(20.0, connect=8.0)


def base_of(provider: str, base_url: str | None) -> str:
    base = (base_url or DEFAULT_BASE_URLS.get(provider, "")).rstrip("/")
    return base


def _v1(base: str) -> str:
    if not base:
        return ""
    return base if base.endswith("/v1") else base + "/v1"


def _headers(provider: str, key: str) -> dict:
    if provider == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01",
                "content-type": "application/json"}
    # 本地推理服务（Ollama/LM Studio/llama.cpp/vLLM）常常不校验 Key，
    # 没填就不发 Authorization —— 发空的 "Bearer " 有些实现会直接 400。
    if not key:
        return {"Content-Type": "application/json"}
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _client() -> httpx.Client:
    # trust_env=False：本机有系统代理时，访问 api.xxx 会 502，是配置面板最常见"假失败"
    return httpx.Client(timeout=TIMEOUT, trust_env=False, follow_redirects=True)


def explain(status: int | None, body: str) -> str:
    b = (body or "")[:400]
    low = b.lower()
    if status == 401 or "invalid api key" in low or "unauthorized" in low or "authentication" in low:
        return "Key 无效或已过期（401）。检查是否复制完整、是否与该供应商匹配"
    if status == 402 or "insufficient" in low or "balance" in low or "quota" in low:
        return "账户余额/额度不足（402/429）"
    if status == 403:
        return "无权访问该模型（403）。部分模型需要单独开通"
    if status == 404:
        return "模型或接口不存在（404）。检查模型标识是否拼错，或 Base URL 是否需要带 /v1"
    if status == 429 or "rate limit" in low:
        return "触发限流（429），稍后重试或降低并发"
    if status and 500 <= status < 600:
        return f"供应商服务异常（{status}），稍后重试"
    if status is None:
        # 本地模型最常见的失败是"服务没起"，报错原文只有 Connection refused，用户看不懂
        if any(t in low for t in ("connection refused", "connecterror", "actively refused",
                                  "10061", "failed to connect", "nodename nor servname")):
            return ("连不上这个地址。若是本地模型（Ollama / LM Studio / llama.cpp / vLLM），"
                    "请先确认服务已启动、端口与 Base URL 一致")
        if any(t in low for t in ("timed out", "timeout")):
            return "连接超时。本地模型首次加载较慢可稍后重试；云端模型检查网络/代理"
        return f"网络不可达：{b[:160]}"
    return f"HTTP {status}：{b[:160]}"


def list_models(provider: str, base_url: str | None, key: str) -> dict:
    """拉取可用模型列表（OpenAI 兼容 /v1/models；Anthropic /v1/models）"""
    base = base_of(provider, base_url)
    if not key and not key_optional(provider):
        return {"ok": False, "message": "未填写 API Key", "models": []}
    if provider == "comfyui":
        return {"ok": False, "message": "本地 ComfyUI 请在「本地ComfyUI」页管理模型", "models": []}
    if provider == "cowagent":
        return {"ok": False, "message": "本地 Agent 无需拉取模型列表", "models": []}
    url = _v1(base) + "/models"
    t0 = time.time()
    try:
        with _client() as c:
            r = c.get(url, headers=_headers(provider, key))
        ms = int((time.time() - t0) * 1000)
        if r.status_code >= 400:
            return {"ok": False, "ms": ms, "status": r.status_code,
                    "message": explain(r.status_code, r.text), "models": []}
        data = r.json()
        items = data.get("data") if isinstance(data, dict) else data
        ids = []
        for it in items or []:
            if isinstance(it, dict):
                mid = it.get("id") or it.get("name")
                if mid:
                    ids.append(mid)
            elif isinstance(it, str):
                ids.append(it)
        ids = sorted(set(ids))
        return {"ok": True, "ms": ms, "status": r.status_code, "models": ids}
    except Exception as e:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "status": None,
                "message": explain(None, f"{type(e).__name__}: {e}"), "models": []}


def verify(provider: str, base_url: str | None, key: str, model: str,
           prompt: str = "只回复两个字：连通") -> dict:
    """最小真实调用：验证 Key + 模型 + Base URL 三者都对"""
    base = base_of(provider, base_url)
    if provider == "comfyui":
        return {"ok": False, "message": "本地生图请在「本地ComfyUI」页测试，这里不适用", "ms": 0}
    if not key and not key_optional(provider):
        return {"ok": False, "message": "未填写 API Key", "ms": 0}
    if not model:
        return {"ok": False, "message": "未填写模型标识", "ms": 0}

    if provider == "anthropic":
        url = _v1(base) + "/messages"
        payload = {"model": model, "max_tokens": 16,
                   "messages": [{"role": "user", "content": prompt}]}
    elif provider == "cowagent":
        # 本地 Agent 的实际协议是 POST /api/chat {message, model}（见 ai_service.chat_with_provider），
        # 早期探测却用 OpenAI 兼容 /v1/chat/completions → 永远 404，看起来像"本地助手坏了"
        url = base.rstrip("/") + "/api/chat"
        payload = {"message": prompt, "model": model}
    else:
        url = _v1(base) + "/chat/completions"
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": 16, "temperature": 0, "stream": False}

    t0 = time.time()
    try:
        with _client() as c:
            r = c.post(url, headers=_headers(provider, key), json=payload)
        ms = int((time.time() - t0) * 1000)
        if r.status_code >= 400:
            return {"ok": False, "ms": ms, "status": r.status_code,
                    "message": explain(r.status_code, r.text), "endpoint": url}
        try:
            data = r.json()
        except Exception:
            return {"ok": False, "ms": ms, "status": r.status_code,
                    "message": "返回不是 JSON，可能 Base URL 指向了网页而不是 API",
                    "endpoint": url}
        text = ""
        if provider == "cowagent":
            text = data.get("response") or data.get("text") or ""
        elif provider == "anthropic":
            parts = data.get("content") or []
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        else:
            ch = (data.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            text = msg.get("content") or ch.get("text") or ""
        usage = data.get("usage") or {}
        return {"ok": True, "ms": ms, "status": r.status_code, "endpoint": url,
                "sample": (text or "").strip()[:80], "usage": usage,
                "model_echo": data.get("model")}
    except Exception as e:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "status": None,
                "message": explain(None, f"{type(e).__name__}: {e}"), "endpoint": url}
