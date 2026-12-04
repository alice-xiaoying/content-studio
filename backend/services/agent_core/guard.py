# -*- coding: utf-8 -*-
"""Agent 护栏（第 77 批 P2）—— 防死循环 + 省钱。

抄自 CowAgent 的 agent_stream.py（实测有效的规则）：
  1. 同工具同参数连调 5 次 → 停（哪怕每次都成功，防"成功但没进展"的循环）
  2. 同工具同参数连败 3 次 → 停
  3. 同工具连败 8 次 → 整体中止，告诉人换个说法

再加我们自己的成本护栏（用户明确要求"一定情况下节省成本"）：
  4. 单次任务预算上限（默认 2 元）—— 花钱的工具累计
  5. 相同工具+相同参数的**成功结果缓存** —— 不重复花钱
  6. 达标短路：硬指标已达标就不再调审图模型（沿用 refine_loop 的思路）
"""
from __future__ import annotations

import hashlib
import json
import time

DEFAULT_BUDGET = 2.0        # 元，单次任务的模型调用预算
DEFAULT_MAX_TURNS = 12


def hash_call(name: str, args: dict) -> str:
    s = json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.md5((name + "|" + s).encode()).hexdigest()[:10]


class Guard:
    def __init__(self, budget: float = DEFAULT_BUDGET,
                 max_turns: int = DEFAULT_MAX_TURNS,
                 deadline: float | None = None):
        self.budget = budget
        self.max_turns = max_turns
        self.deadline = deadline
        self.spent = 0.0
        self.turn = 0
        self.history: list[tuple[str, str, bool]] = []   # (name, hash, ok)
        self.cache: dict[str, dict] = {}
        self.consecutive_fails = 0        # 跨工具连续失败（熔断用）
        self.last_error = ""
        self.last_block_soft = False     # 本次拒绝是否只是"这个工具别再用"

    def cached(self, name: str, args: dict) -> dict | None:
        return self.cache.get(hash_call(name, args))

    def remember(self, name: str, args: dict, result: dict,
                 cache: bool = True) -> None:
        h = hash_call(name, args)
        ok = bool(result.get("ok", True))
        self.history.append((name, h, ok))
        if ok:
            if cache:
                self.cache[h] = result
            self.consecutive_fails = 0
        else:
            self.consecutive_fails += 1
            self.last_error = str(result.get("error") or "")[:120]

    def check(self, name: str, args: dict, cost: float = 0.0) -> tuple[bool, str]:
        """调工具前检查。返回 (可以调, 拒绝原因)。

        `self.last_block_soft` 区分两档拒绝：
          · 硬拒绝（预算/时间/轮次/熔断/连败）—— 环境或成本问题，整轮停手
          · 软拒绝（单工具计数上限/同参数绕圈）—— 只是"这个工具别再用"，
            把原因回灌给模型让它换工具，**不该把整个任务一起终止**。
            （实测：写一篇文章要搜 3–4 次，旧逻辑第 4 次直接把任务判死。）
        """
        self.last_block_soft = False
        if self.turn >= self.max_turns:
            return False, f"已达最大轮次 {self.max_turns}，停下来交给人判断"
        if self.deadline and time.monotonic() > self.deadline:
            return False, "已到时间预算，停下来交给人判断"
        if self.spent + cost > self.budget:
            return False, (f"再调 {name} 会超出预算 "
                           f"（已花 {self.spent:.2f} / 上限 {self.budget:.2f} 元）")

        # 熔断：不同工具连着失败，说明是环境问题（没 Key/断网/库坏了），
        # 再试只是烧钱 —— 立刻停，把已有产物和错误一起交给人。
        if self.consecutive_fails >= 3:
            return False, (f"连续 {self.consecutive_fails} 次工具失败"
                           f"（最后：{self.last_error}），熔断交给人处理")

        h = hash_call(name, args)
        recent = list(reversed(self.history))

        # 按工具名计次（不限参数）：build_plan 这类工具调两次就该警觉了。
        # 开源实现只查"同参数"，但模型换个参数重调照样绕圈 —— 实测踩到。
        name_calls = sum(1 for n, _hh, _ok in self.history if n == name)
        cap = {"build_plan": 1, "quality_gate": 1, "screenshot": 2,
               "web_search": 5, "see_image": 8, "web_images": 3,
               "draft": 4,
               # 执行类：装环境/起服务天然要来回试几条命令，3 次是捆住手脚
               "run_command": 20, "run_python": 8, "pip_install": 4,
               "start_process": 6, "stop_process": 6, "process_output": 10,
               "http_request": 8, "sysinfo": 2, "check_port": 6,
               "open_url": 4}.get(name, 3)
        if name_calls >= cap:
            self.last_block_soft = True
            return False, (f"工具 {name} 已调用 {name_calls} 次（上限 {cap}），"
                           "换别的工具继续，别停在这")

        same = 0
        for n, hh, _ok in recent:
            if n == name and hh == h:
                same += 1
            else:
                break
        # 有些工具"再查一次"没有意义（环境不会几秒内变）。不能只数"连续"：
        # 实测模型会 A→B→A 来回查（sysinfo→check_port→sysinfo），连续计数永远是 0。
        # 所以在最近 6 次里数同名同参数，超过就软拒绝。
        same_cap = {"sysinfo": 1, "get_time": 1, "list_processes": 1,
                    "check_port": 2, "find_files": 2, "list_dir": 2}.get(name)
        if same_cap is not None:
            window = self.history[-6:]
            total = sum(1 for n, hh, _ok in window if n == name and hh == h)
            if total >= same_cap:
                self.last_block_soft = True
                return False, (f"工具 {name} 用相同参数已调 {total} 次，结果不会变，"
                               "直接用上面的结果继续（信息够了就 answer）")
        if same >= 5:
            self.last_block_soft = True
            return False, f"工具 {name} 用相同参数已调 {same} 次，判为死循环"

        fails = 0
        for n, _hh, ok in recent:
            if n == name and not ok:
                fails += 1
            elif n == name:
                break
            else:
                break
        if fails >= 3:
            return False, f"工具 {name} 连续失败 {fails} 次，停止重试"

        all_fails = 0
        for n, _hh, ok in recent:
            if n == name and not ok:
                all_fails += 1
            else:
                break
        if all_fails >= 8:
            return False, "工具连续失败 8 次，建议换个思路或把任务拆小"
        return True, ""

    def charge(self, cost: float) -> None:
        self.spent += max(0.0, float(cost))

    def tick(self) -> None:
        self.turn += 1

    def status(self) -> dict:
        return {"turn": self.turn, "max_turns": self.max_turns,
                "spent": round(self.spent, 3), "budget": self.budget,
                "cached": len(self.cache), "calls": len(self.history),
                "fails": self.consecutive_fails, "last_error": self.last_error}
