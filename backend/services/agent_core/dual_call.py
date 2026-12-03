# -*- coding: utf-8 -*-
"""双轨工具调用（第 77 批 P1）—— 原生 function calling + JSON 提示词降级。

同一份工具注册表，两种喂法：
  轨道 A（原生）：payload.tools = schema，模型返回 tool_calls，直接执行。
  轨道 B（降级）：把工具列表写进 prompt，模型返回 JSON {"tool":"...","args":{...}}。

降级触发条件：
  · 模型不支持（请求 400 / tools 字段被拒）
  · 没有 tool_calls 但文本里有合法的 {"tool":...} JSON
  · 显式 force_json=True

用户拍板"走双路"，这个模块就是那两条路的分流器。
"""
from __future__ import annotations

import json
import re

from services.agent_core.tools import Registry


def extract_json_tool(text: str, registry: Registry) -> dict | None:
    """降级轨道：从模型文本里抠出 {"tool":..., "args":...}。"""
    if not text:
        return None
    # 先试整段 JSON（可能包在 ```json 里）
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    name = obj.get("tool") or obj.get("name")
    args = obj.get("args") or obj.get("arguments") or {}
    if not name or not registry.get(str(name)):
        return None
    if not isinstance(args, dict):
        return None
    return {"name": str(name), "args": args}


async def ask(registry: Registry, system: str, user: str, *,
              function_name: str = "agent_assistant",
              force_json: bool = False, temperature: float = 0.3,
              timeout: float = 120, groups: list[str] | None = None,
              max_tokens: int = 1024,
              meta: dict | None = None) -> dict:
    """问模型下一步调哪个工具。返回 {"name","args","mode","raw","error"}。

    `max_tokens` 由调用方按"思考等级"给：推理型模型把 token 全花在
    reasoning_content 上时，给 1024 会导致工具调用被截断（实测空 content）。
    """
    from services.ai_service import AiService
    meta = meta if meta is not None else {}

    if not force_json:
        # ── 轨道 A：原生 function calling ──────────────────
        try:
            raw = await AiService.chat_deepseek(
                system, user, temperature=temperature, timeout=timeout,
                function_name=function_name, meta=meta,
                extra_params={"max_tokens": max(512, int(max_tokens or 1024)),
                              "_tools": registry.openai_schemas(groups)})
            calls = meta.get("tool_calls") or []
            if calls:
                c = calls[0]
                fn = c.get("function") or {}
                name = fn.get("name") or ""
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    args = {}
                if registry.get(name):
                    return {"name": name, "args": args, "mode": "native", "raw": raw}
        except Exception as e:
            # 不支持工具调用的模型会 400；落到降级轨道，不当成致命错误
            meta["native_error"] = str(e)[:200]

        # 原生返回了文本但里面是 JSON 工具 → 也算成功（少一次调用）
        got = extract_json_tool(meta.get("last_text") or "", registry)
        if got:
            got.update(mode="native-text", raw="")
            return got

    # ── 轨道 B：JSON 提示词降级 ─────────────────────────────
    prompt = system + "\n\n" + registry.prompt_text(groups) + """
只输出 JSON，不要输出别的：{"tool":"工具名","args":{"参数名":"值"}}
如果没有合适的工具，输出：{"tool":"done","args":{}}
"""
    m2: dict = {}
    try:
        raw2 = await AiService.chat_deepseek(
            prompt, user, temperature=temperature, timeout=timeout,
            function_name=function_name, meta=m2,
            extra_params={"max_tokens": max(384, int(max_tokens or 512) // 2)})
        meta["last_text"] = raw2
        got = extract_json_tool(raw2, registry)
        if got:
            got.update(mode="json", raw=raw2)
            return got
        if re.search(r'"tool"\s*:\s*"done"', raw2 or ""):
            return {"name": "done", "args": {}, "mode": "json", "raw": raw2}
    except Exception as e:
        meta["json_error"] = str(e)[:200]
    return {"name": None, "args": {}, "mode": "none", "raw": "",
            "error": meta.get("native_error") or meta.get("json_error") or "无法解析工具调用"}
