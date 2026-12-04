# -*- coding: utf-8 -*-
"""工具注册表（第 77 批 P0）—— 编辑器能力的统一入口。

一个工具 = 一份定义（给模型看）+ 一个执行函数（干活）。
注册表同时产出两种 schema：
  · openai_schema() —— 原生 function calling
  · prompt_text()   —— JSON 提示词降级（本地模型不支持 tool call 时用）
这就是"双轨"的落地点：同一份定义，两种喂法。

设计原则（来自 Anthropic 工具工程 + CowAgent 实践）：
1. 工具描述写给模型看，输入输出清晰，不让模型数行数/转义大段代码。
2. 工具只做一件事，结果结构化（dict），便于回灌。
3. 破坏性操作标 `confirm=True`，Agent 必须停下来问人。
4. 只读/确定性工具标 `cost=0`，可放心多调；要花钱的标 `cost>0`，由护栏管。
"""
from __future__ import annotations

import asyncio
import functools
import inspect
import json
import time
from typing import Any, Callable


class Tool:
    def __init__(self, name: str, desc: str, params: dict,
                 fn: Callable, *, cost: float = 0.0,
                 confirm: bool = False, group: str = "general",
                 timeout: float = 0.0, cache: bool = True, ttl: float = 0.0):
        self.name = name
        self.desc = desc
        self.params = params          # JSON Schema 的 properties
        self.fn = fn
        self.cost = cost              # 估算的模型调用花费（元），0=不花钱
        self.confirm = confirm        # 破坏性操作要点头
        self.group = group
        self.timeout = timeout        # 单次执行超时（秒），0=不限（看门狗）
        # 结果能不能缓存：确定性工具（读文件/体检）能；执行命令/起服务不能 ——
        # 改完文件再跑一次 `git status`，命中旧缓存就是骗人。
        self.cache = cache
        # 短时缓存（秒）：环境/端口这类"几秒内不会变"的查询，同一次任务里
        # 模型反复问就回放上一次的结果。实测它会 sysinfo→check_port→sysinfo
        # 来回查，最后一次被护栏挡住，结果反而把数据弄丢了。
        self.ttl = ttl

    def openai_schema(self) -> dict:
        """原生 function calling 格式。"""
        required = [k for k, v in self.params.items()
                    if isinstance(v, dict) and v.get("required")]
        props = {}
        for k, v in self.params.items():
            v = dict(v or {})
            v.pop("required", None)
            props[k] = v
        return {"type": "function", "function": {
            "name": self.name,
            "description": self.desc,
            "parameters": {"type": "object", "properties": props,
                           "required": required},
        }}

    def prompt_line(self) -> str:
        """JSON 提示词降级格式：一行说清怎么调。"""
        args = ", ".join(f"{k}:{v.get('type','string')}"
                         for k, v in self.params.items())
        return f"- {self.name}({args})：{self.desc}"

    async def execute(self, args: dict | None = None) -> dict:
        args = args or {}
        t0 = time.monotonic()
        try:
            # 同步工具（SQLAlchemy CRUD 等）丢线程池，绝不阻塞 Agent 的事件循环。
            # 异步工具（AI 调用）直接 await。
            if inspect.iscoroutinefunction(self.fn):
                coro = self.fn(**args)
            else:
                loop = asyncio.get_running_loop()
                coro = loop.run_in_executor(None, functools.partial(self.fn, **args))
            # 看门狗：一个工具卡死不能把整个循环拖死（截图/联网最容易卡）
            r = await asyncio.wait_for(coro, timeout=self.timeout) if self.timeout else await coro
            # lambda 包异步函数时上面拿到的是 coroutine，这里统一 await
            if inspect.isawaitable(r):
                r = await asyncio.wait_for(r, timeout=self.timeout) if self.timeout else await r
            if not isinstance(r, dict):
                # 工具返回 JSON 字符串 → 解成 dict，避免双重包装
                if isinstance(r, str):
                    try:
                        parsed = json.loads(r)
                        r = parsed if isinstance(parsed, dict) else {"result": r}
                    except Exception:
                        r = {"result": r}
                else:
                    r = {"result": r}
            r.setdefault("ok", True)
        except asyncio.TimeoutError:
            r = {"ok": False, "error": f"工具 {self.name} 超时（>{self.timeout:.0f}s）已中止",
                 "_timeout": True}
        except Exception as e:
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        r.setdefault("_tool", self.name)
        r.setdefault("_ms", int((time.monotonic() - t0) * 1000))
        return r


class Registry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def add(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"工具重名：{tool.name}")
        self._tools[tool.name] = tool

    def register(self, name: str, desc: str, params: dict, *,
                 cost: float = 0.0, confirm: bool = False, group: str = "general"):
        """装饰器注册，简洁写法。"""
        def deco(fn):
            self.add(Tool(name, desc, params, fn, cost=cost,
                          confirm=confirm, group=group))
            return fn
        return deco

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def openai_schemas(self, groups: list[str] | None = None) -> list[dict]:
        return [t.openai_schema() for t in self._tools.values()
                if not groups or t.group in groups]

    def prompt_text(self, groups: list[str] | None = None) -> str:
        lines = [t.prompt_line() for t in self._tools.values()
                 if not groups or t.group in groups]
        return "可用工具：\n" + "\n".join(lines)

    async def execute(self, name: str, args: dict | None = None) -> dict:
        t = self.get(name)
        if not t:
            return {"ok": False, "error": f"未知工具：{name}", "_tool": name}
        return await t.execute(args)


REGISTRY = Registry()
