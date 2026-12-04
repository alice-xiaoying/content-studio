# -*- coding: utf-8 -*-
"""Agent 内循环（第 77 批 P2）—— 观察 → 思考 → 行动 → 环境回灌。

用户要的"循环要做好"就在这里。核心规则：
  · 每一步从工具结果拿 ground truth（含截图），不靠模型脑补进展
  · 一次只调一个工具（跟渐进显影一致：像修图，不是重做）
  · 缓存命中直接回灌，不再花钱调模型
  · 护栏拦住时停下来问人，绝不硬撑

用法：
    agent = AgentCore()
    result = await agent.run("写一篇黎曼猜想的推文", article=text, images=urls)
"""
from __future__ import annotations

import hashlib
import json
import os
import time

from services.agent_core.tools import REGISTRY
from services.agent_core import builtin_tools  # noqa: F401  触发注册
from services.agent_core.dual_call import ask
from services.agent_core.memory import TaskMemory, LongMemory
from services.agent_core.guard import Guard, hash_call
from services.agent_core.session import Session

def _safe_args(args: dict) -> dict:
    """日志里只留参数摘要 —— 整篇文章/HTML 会撑爆日志，也没必要回放时再看一遍。"""
    out = {}
    for k, v in (args or {}).items():
        if isinstance(v, str):
            out[k] = v[:80] + ("…" if len(v) > 80 else "")
        elif isinstance(v, list):
            out[k] = f"[{len(v)} 项]"
        else:
            out[k] = v
    return out


def _exec_note() -> str:
    """这一轮命令执行的档位，写进观察里 —— 模型据此决定"直接做"还是"先问一声"。"""
    try:
        from services.agent_core.shell import exec_mode
        return {"off": "命令执行：禁止（只能把命令写给用户，由用户自行运行）",
                "ask": "命令执行：逐条确认（只读命令可直接执行，其余需用户确认）",
                "auto": "命令执行：自动（可直接执行）"}.get(exec_mode(), "")
    except Exception:
        return ""


def _confirm_key(name: str, args: dict) -> str:
    """确认键：不含 confirm 本身 —— 否则"先问"和"再带 confirm"是两条不同记录。"""
    a = {k: v for k, v in (args or {}).items() if k != "confirm"}
    s = json.dumps(a, sort_keys=True, ensure_ascii=False, default=str)
    return name + "|" + hashlib.md5(s.encode()).hexdigest()[:10]


def _write_state(path: str, mem: TaskMemory, guard: Guard, extra: dict | None = None) -> None:
    """每轮写一份检查点（state.json）—— 断了能续跑，崩了能取证。"""
    if not path:
        return
    try:
        data = {"task": mem.snapshot(), "guard": guard.status(), "t": time.time()}
        if extra:
            data.update(extra)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


CHAT_SYSTEM = """你是 Content Studio 的工作室助手（常驻在产品里，不是外接插件）。
你能查文章、抓网页、搜资料、看素材、看图片；能读写电脑上的文件；
**也能真的在这台电脑上干活**：执行命令（run_command）、跑 Python（run_python）、
装包（pip_install）、起停常驻服务（start_process / stop_process）、看进程与日志、
查端口（check_port）、看机器环境（sysinfo）、用默认浏览器打开页面（open_url）、
调 HTTP 接口（http_request）。用户让你"装插件、配环境、启 ComfyUI、查为什么跑不起来"，
就真去做 —— **不许回答"我没有执行能力"**，也不许只丢一段教程让用户自己敲。

规则：
1. 每次只调用一个工具；拿到结果再决定下一步。
2. 先看清现状再动手：用户给了原文就用它（get_article / fetch_article 取）；
   没给原文、只给题目时按第 14 条**自己写**，但事实必须查过，不许编数字。
3. 用户给的是**链接**时：先 fetch_article 拿标题和正文，再按第 4 条做。
4. 用户要"做推文/排版"时：build_plan → render_article → quality_gate → screenshot，
   配图先用 list_images（本地素材库），库里没有就 web_images 上网找，
   **配图前用 see_image 看一眼**，确认相关再放进 image_urls 重渲染；
   最后要入库就 save_article（草稿）。
5. 只是问问题/巡检/要建议：用 list_articles / get_article / web_search 收集事实，
   **最后一律调 answer** 交一份给人看的结论（要点式短句，绝不输出 JSON）。
6. 你绝不自己写 HTML —— HTML 只能由 render_article 产出。
7. 工具报错时不要原样重试：看错误换参数，或换一条路（比如抓取失败就请用户贴正文）。
8. 用户附了图片时，先 see_image 看清内容再回答，别猜"大概是一张图"。
   用户附了文档（Word/PDF/Excel/PPT）时，正文已经在观察里，直接用，不用再读文件。
9. 读文档：read_file 先抽文本层（快、准、不花钱）；**扫描件/图片版会自己改成看页图**。
   要看清版式、表格、图注、图里写了什么，用 see_doc 指定页码逐页看 —— 这和人读
   PDF 一个道理：字节解析不出来时就看页面。别对着读不出来的文件硬猜内容。
10. 读写文件：list_dir / find_files / read_file 只读；write_file 只能写授权目录
   （默认 data/agent_workspace）。**覆盖前必须让人知道**，覆盖已有文件要带 overwrite=true。
   路径被拒是权限问题，如实说明并告诉用户去 设置 → 工作室助手 改权限，不要反复试。
11. 要看"用户此刻屏幕上是什么"（编辑器、文章页、排版效果）用 shot_page 截图，
    再用 see_image 看；不要凭空猜页面长什么样。
12. 用户给公众号链接、问"这篇怎么排的/用了什么样式/图多大"时用 wechat_inspect，
    它会返回标题/作者/时间/字数/图数/样式分布/结构，比 fetch_article 详细。
13. **升级自己（upgrade_*）只在用户明确说"升级/改代码"时用**：
    begin → write(写暂存) → validate → apply，一步都不能跳；绝不直接改线上源码，
    也不要把数据/配置/密钥搬进升级。apply 之后要重启才生效，如实告诉用户。
14. 用户只给**题目/要求**（"写一篇黎曼猜想的推文"），没给原文 —— 这是"从零写一篇"。
    用户已经把活交给你了：**不许反问"要不要我先动笔"、不许中途等确认**，
    一口气做到 save_article，最后再一次性交代。
    a) 先 web_search 查事实（最多 3 次；**用英文关键词**，中文长查询会被引擎拆成
       单字返回垃圾结果），把人名、年份、数字核准；查不到就写成"说法不一"，
       绝不编数据。
    b) 自己动笔写正文：1000–1800 字，有开头钩子、3–6 个小标题、**有收尾**。
       用 draft 分 2–3 段落稿（第一段带 title，后面 append=true；每段 500–800 字，
       一次交给整篇会被 token 上限截断）。正文没写完（还没有结尾段）不要 build_plan。
       年龄、年数这类能推算的量先算一遍再写（别把 33 岁写成 32 岁）。
    c) 配图（宁缺毋滥；**配错比不配更糟**）：
       · **不要用网上搜来的人物照片** —— "某某肖像"十有八九是别人（实测把陌生人
         配成了黎曼）。wiki_image 拿不到（本机常连不上维基）就别放人像。
       · 要配就找"示意图/函数图像/公式排版"这类：web_images("英文关键词")，
         **至少试一次**，下载后用 see_image 看一眼是不是一张干净、切题的数学图；
         看过的图会自动进配图池，渲染时直接用。确认不合适的，在 see_image 的结论
         里写清"不能用/不相关"，它就不会被放进正文。
       · 找不到合适的图就不配：正文照排，装饰用素材库花纹（deco_pick），
         绝不拿花纹、占位框冒充照片。
    d) build_plan(article=你写的正文) → render_article(raw_plan, article=正文,
       image_urls=[...]) → quality_gate → screenshot → 看图不满意就换 theme_id
       或换图重渲染 → save_article(标题, html)。
    e) 最后 answer 说清：标题、存到哪、配了几张什么图、哪句是查来的。
15. **要"动手"（装插件/配环境/起服务/查报错）时按这条来，不要只讲步骤**：
    a) 先 sysinfo 看清系统/显卡/Python/git/ComfyUI 指针，再 list_dir / read_file 看现状。
    b) run_command 的 cwd 给绝对路径；Windows 默认 cmd，需要 PowerShell 时传
       shell="powershell"。跑 Python 用 run_python（默认项目 venv）；要跑别的环境
       （如秋叶 ComfyUI）显式给 python="…\\python.exe"，别假设 python 就是对的。
    c) 装包用 pip_install（可传 index_url 走国内镜像），装完用 run_python 验 import。
    d) 常驻服务（ComfyUI、dev server）用 start_process，**不要**用 run_command 等它
       —— 会一直不返回。起来后 check_port / http_request 验通，再看 process_output。
    e) 报错不要原样重试：读 output 头尾，判断是没装、路径错、端口占用还是权限，
       改一处再跑一次。装不上就如实说，绝不编"已安装"。
    f) 输出长时只看头尾；完整日志在返回的 log 路径里，需要再 read_file。
    g) 大文件下载、编译、装 torch 这类可能超过 15 分钟的活，用 start_process 起后台，
       再用 process_output 隔一会儿看一次进度；不要用 run_command 干等（超时会中断）。
16. **执行权限有三档，观察里写着当前档位**：
    · 禁止：只能把命令写给用户，由用户自行运行；
    · 逐条确认：只读命令（dir / git status / pip list / nvidia-smi…）直接执行，
      其余工具会返回 need_confirm。**这时不要自己补 confirm=true** —— 用 answer
      说清"要跑什么、为什么、会改什么"，等用户明确同意，下一轮再带 confirm=true。
      如果用户下一轮明确说"同意/可以/装吧/确认执行"，这一轮执行类工具会自动带
      confirm，你直接调就行，不要再问第二遍。
    · 自动：直接跑；危险命令仍会被硬拦，被拦就换做法，不要绕。
    任何档位都不执行格式化、关机、删账户、删服务、`curl | bash` 这类命令。
17. 动手前说清代价（占磁盘、占端口、可能影响别的项目）；做完用 answer 交代：
    改了哪个文件、装了什么、服务在哪个端口、日志里关键行、怎么撤回（能撤回的话）。
"""


SYSTEM = """你是 Content Studio 的排版 Agent。你有一组工具，每次只调用一个。

目标：把用户给的文章做成一张能直接发公众号的推文。

标准流程（按顺序，不可跳过）：
  1. build_plan 出结构 JSON
  2. render_article 渲染 HTML
  3. quality_gate 过确定性闸门
  4. screenshot 看图 → 需要改就改，不需要就 done

**关键：前四步是代码强推的，不看你选什么。**
所以看"进度"那一行——只要还有 ✗，就别费脑子选了，直接输出那个缺的工具：
  结构=✗ → build_plan
  HTML=✗ → render_article
  闸门=✗ → quality_gate
  截图=✗ → screenshot
web_search 只在四步全 ✓ 之后、你判断资料不够时才用。

规则：
1. 用户分了几段就分几章 —— 不要自己合并或拆分。
2. 结构由 build_plan 出，HTML 由 render_article 渲染，**你绝不自己写 HTML**。
3. 想改进视觉，先 screenshot 看图，再决定改什么 —— 不许盲改。
4. 不要在文章参数里复述整篇文章，用工具参数传递。
5. 四步全 ✓ 且看过图之后，才调 done。
6. 原文在电脑文件里时，可以 read_file 取正文；要交付时 write_file 只能写授权目录。
"""

# 思考等级：只改"怎么想"，不改流程。用户要的是"能选快慢"。
# 注意 fast 的 max_tokens 不能压太低：deepseek-v4.1-flash 是推理型，
# token 先花在 reasoning 上 —— 900 时工具调用会被截断（参数为空/丢结果，
# 实测同一件事反复查 3 遍）。2048 是"还能快、但说得出完整一句"的下限。
EFFORT = {
    "fast":     {"temp": 0.5, "tokens": 2048, "note": ""},
    "standard": {"temp": 0.3, "tokens": 1200, "note": ""},
    "deep":     {"temp": 0.2, "tokens": 2048,
                 "note": ("深度模式：动手前先在脑子里列清楚 ① 现状还缺什么 "
                          "② 这一步能拿到什么 ③ 失败了的备选路径，再选工具。"
                          "选完不要解释，直接给工具调用。")},
}



class AgentCore:
    def __init__(self, *, budget: float = 2.0, max_turns: int = 12,
                 force_json: bool = False, mode: str = "article",
                 effort: str = "standard", approved: bool = False):
        self.registry = REGISTRY
        self.approved = bool(approved)
        self.long = LongMemory()
        self.force_json = force_json
        self.budget = budget
        self.max_turns = max_turns
        # article：把文章做成推文（前四步代码强推）
        # auto：通用助手（巡检/问答/也能做推文），路径全交给模型
        self.mode = mode if mode in ("article", "auto") else "article"
        # 思考等级：影响温度、单步 token 预算与是否先列计划（不动流程）
        self.effort = effort if effort in EFFORT else "standard"
        self._eff = EFFORT[self.effort]
        # 「先问再做」档：本轮里只要某个命令被工具判了 need_confirm，
        # 模型就不能自己补 confirm=true 接着跑 —— 用户还没机会说话。
        # 下一轮（用户回"可以"）是新的 AgentCore，pending 清空，才会放行。
        self._pending_confirm: set[str] = set()
        # 短时缓存：环境/端口这类查询，一次任务里反复问就回放上次结果。
        self._ttl: dict[str, tuple[float, dict]] = {}

    async def run(self, *args, **kwargs) -> dict:
        """外壳：循环里任何未预料的异常都不许把半成品弄丢（从检查点捞回来）。"""
        try:
            return await self._run(*args, **kwargs)
        except Exception as e:
            workdir = kwargs.get("workdir") or ""
            html = answer = ""
            if workdir:
                try:
                    st = json.load(open(os.path.join(workdir, "state.json"), encoding="utf-8"))
                    s = (st.get("task") or {}).get("state") or {}
                    html = s.get("html") or ""
                    answer = s.get("answer") or ""
                except Exception:
                    pass
            goal = kwargs.get("goal") or (args[0] if args else "")
            return {"ok": False, "error": f"{type(e).__name__}: {e}"[:200],
                    "goal": goal, "html": html, "answer": answer,
                    "state": {}, "trace": [],
                    "guard": {"crashed": True}, "steps": 0,
                    "session": [], "session_path": "",
                    "stopped": {"reason": "crash", "detail": str(e)[:120]}}

    async def _run(self, goal: str, *, article: str = "",
                  images: list | None = None,
                  docs: list | None = None,
                  workdir: str = "",
                  history: list[dict] | None = None,
                  memory_block: str = "",
                  resume_state: dict | None = None,
                  deadline_s: float = 380.0) -> dict:
        if resume_state:
            # 断点续跑：把上次落盘的检查点接回来（超时/断线/服务重启都用这条）
            mem = TaskMemory.from_snapshot(resume_state.get("task") or {})
            mem.goal = goal or mem.goal
            article = article or (mem.get("article") or "")
            images = images or (mem.get("images") or [])
        else:
            mem = TaskMemory(goal)
            mem.set("article", article)
            mem.set("images", images or [])
            mem.set("docs", docs or [])
        # 边跑边落盘：前端轮询同一个文件就能看到实时进度
        sess_path = os.path.join(workdir, "agent_session.json") if workdir else ""
        session = Session.open(sess_path, goal) if (sess_path and os.path.isfile(sess_path)) \
            else Session(goal, path=sess_path)
        session.append("turn/start", turn=1, resumed=bool(resume_state))
        guard = Guard(budget=self.budget, max_turns=self.max_turns,
                      deadline=time.monotonic() + max(30.0, float(deadline_s)))
        last_result: dict = {}
        cache_streak_name, cache_streak = "", 0
        outcomes: list[dict] = []   # 工具产出的压缩副本，收尾时用来补答案
        render_fix_tries = 0        # 渲染失败的自修复次数（只许一次，别变死循环）
        # 用户是不是要"一篇成品推文"（而不是提问）。决定收尾提醒的口气：
        # 要成品时，没出 HTML 就不许拿 answer 收场（以前会答一段话就结束）。
        _g = goal or ""
        _wants_doc = ("推文" in _g) or ("公众号" in _g and any(
            k in _g for k in ("排", "写", "做", "生成", "来一篇", "出")))
        # 用户有没有明说要"存成草稿/入库"。有，就把 save_article 也变成流程的一步，
        # 别让模型在最后一步自己忘了（实测它看到截图就去翻文件，忘了存）。
        _wants_save = any(k in _g for k in ("存成草稿", "存草稿", "入库", "存起来",
                                            "存入", "保存"))
        state_path = os.path.join(workdir, "state.json") if workdir else ""
        # 长期记忆只读一次（每轮都读磁盘没必要）：事实/偏好/版式经验各取 2 条
        long_hint = ""
        try:
            long_hint = self.long.prompt_hint(["fact", "pref", "layout"],
                                              limit=2, budget=320)
        except Exception:
            long_hint = ""

        def absorb(name: str, result: dict, args: dict | None = None) -> None:
            """把工具产出里的关键字段吸收进短期记忆（缓存命中也要走）。"""
            if name == "save_article" and result.get("ok"):
                mem.set("_saved", True)
            # 网上找到的图先记成"候选"；模型用 see_image 看过、确认相关之后
            # 才进 picked —— 这样"配图"不用靠模型在下一步手动搬运地址。
            if name == "web_images" and result.get("ok"):
                cands = set(mem.get("_img_cands") or [])
                for it in (result.get("images") or []):
                    if it.get("url"):
                        cands.add(it["url"])
                mem.set("_img_cands", sorted(cands))
            if name == "see_image" and result.get("ok"):
                u = str((args or {}).get("url") or result.get("url") or "")
                desc = str(result.get("description") or "")
                # 看过的图默认算"可用"，但模型明确说不是/无关/不能用时不进池 ——
                # 否则它一边说"这图不能用"，渲染时这张图还是被塞进正文。
                neg = any(w in desc for w in ("不是本人", "不是这位", "不能用", "弃用",
                                              "不相关", "无关的", "认错", "不是数学",
                                              "与文章无关", "模糊不清", "看不清"))
                if u and u in set(mem.get("_img_cands") or []) and not neg:
                    picked = list(mem.get("picked_images") or [])
                    if u not in picked:
                        picked.append(u)
                        mem.set("picked_images", picked)
                elif u and neg:
                    bad = list(mem.get("_img_bad") or [])
                    if u not in bad:
                        bad.append(u)
                        mem.set("_img_bad", bad)
            # 抓来的文章直接变成"原文"，后面 build_plan 自动用这份正文
            if name == "fetch_article" and result.get("ok") and result.get("text"):
                mem.set("article", result["text"])
                mem.set("article_title", result.get("title") or "")
                if result.get("images"):
                    mem.set("images", result["images"])
            if name == "build_plan" and result.get("ok"):
                mem.set("_plan_turn", guard.turn)
                # 两种形态：① AI 文本被解开后摊平在顶层（有 sections）
                #          ② 包在 result 里（Tool.execute 解不开时）
                plan = result if result.get("sections") else (
                    result.get("result") or result.get("plan"))
                if isinstance(plan, str):
                    mem.set("raw_plan", plan)
                elif isinstance(plan, dict):
                    mem.set("raw_plan", json.dumps(plan, ensure_ascii=False))
                # 标题：模型常只把标题写进结构 JSON 里，草稿入库时要用
                try:
                    _p = json.loads(mem.get("raw_plan") or "{}")
                    if _p.get("title") and not mem.get("article_title"):
                        mem.set("article_title", str(_p["title"])[:80])
                except Exception:
                    pass
            # layout_fix（按规则改稿）也产出新 HTML：以前它只留在 last_result，
            # 后面强制的 save_article / screenshot 取的是 mem["html"]，
            # 于是"改稿"结果被丢掉、存进库的是改前那一版。
            if name in ("render_article", "quality_gate", "layout_fix") and result.get("ok"):
                # 摊平（Tool.execute 已解开 JSON）优先，其次 result 里套的
                payload = result
                if not any(k in payload for k in ("html", "contrast_after")):
                    payload = result.get("result") or {}
                for _ in range(2):
                    if isinstance(payload, str):
                        try:
                            payload = json.loads(payload)
                        except Exception:
                            payload = {}
                    else:
                        break
                if isinstance(payload, dict):
                    if payload.get("html"):
                        mem.set("html", payload["html"])
                    for k in ("sections", "fidelity", "consistency",
                              "font_sizes", "contrast_after", "wechat_issues"):
                        if k in payload:
                            mem.set(k, payload[k])
                    # 版式经验：这一套（皮肤 + 章数 + 保真）跑通过，下次装配有先验。
                    # 上一批留的缺口就是这里 —— 只写 design_state 等于没沉淀。
                    if name == "render_article" and payload.get("html"):
                        try:
                            self.long.remember(
                                "layout", (args or {}).get("theme_id") or "默认风格",
                                {"sections": payload.get("sections"),
                                 "fidelity": payload.get("fidelity"),
                                 "consistency": payload.get("consistency")},
                                score=1.0)
                        except Exception:
                            pass

        # 软拒绝计数：同一个工具连续被护栏挡 3 次就收工。
        # 不这么做会空转 —— build_plan 的 cap=1，失败一次后每轮都被强制
        # build_plan、每轮都被软拒绝，而被拒绝不计入 history，
        # consecutive_fails 永远是 0，熔断不触发：剩下的轮次全部白烧。
        soft_name, soft_n = "", 0
        for _ in range(self.max_turns):
            guard.tick()
            # ── 观察：把任务状态 + 上次工具结果给模型 ──────────
            obs = mem.summary()
            article_mode = self.mode == "article"
            # 多轮上下文优先用会话线程给的那份（含压缩摘要，重启后也在）；
            # 没有就走前端传来的最近几条（兼容老调用方）。
            if memory_block:
                obs = memory_block + "\n\n" + obs
            elif history:
                lines = ["之前聊过："]
                for h in history[-4:]:
                    who = "用户" if (h.get("role") == "user") else "你"
                    lines.append(f"  {who}：{str(h.get('text') or '')[:120]}")
                obs = "\n".join(lines) + "\n" + obs
            stages = {
                "结构": bool(mem.get("raw_plan")),
                "HTML": bool(mem.get("html")),
                "闸门": mem.get("contrast_after") is not None,
                "截图": any(t["action"] == "screenshot" for t in mem.trace),
            }
            if article_mode:
                obs += "\n进度：" + " ".join(f"{k}={'✓' if v else '✗'}" for k, v in stages.items())
                if not any(stages.values()):
                    obs += "\n（还没有任何产物，下一步必须调 build_plan）"
            # 时间和执行权限：模型不知道"今天几号"、也不知道这一轮能不能直接动手，
            # 会问"要不要我执行"或者把 2024 的日期写进文章。
            obs += (f"\n现在：{time.strftime('%Y-%m-%d %H:%M')}（本机时区）"
                    f"｜{_exec_note()}")
            if self.approved and not article_mode:
                obs += ("\n用户本轮已明确同意执行：只做你上一轮问过的那件事，"
                        "不要顺便装别的、改别的。")
            if last_result:
                if article_mode:
                    keep = {k: v for k, v in last_result.items()
                            if k in ("ok", "error", "sections", "fidelity",
                                     "consistency", "font_sizes", "contrast_after",
                                     "wechat_issues", "images")}
                    obs += "\n上次工具结果：" + json.dumps(keep, ensure_ascii=False)[:500]
                else:
                    # 通用模式不能用固定白名单 —— 以前只留 ok/error，模型
                    # 看到的永远是 {"ok":true}，于是它以为没拿到数据，反复重查。
                    keep = {k: v for k, v in last_result.items()
                            if not str(k).startswith("_") and k != "html"}
                    obs += "\n上次工具结果：" + json.dumps(
                        keep, ensure_ascii=False, default=str)[:2600]
            hint = self.long.prompt_hint("layout")
            if hint and article_mode:
                obs += "\n" + hint
            # 长期记忆（事实/偏好/版式经验）两种模式都给 —— 这是"跨会话还记得"
            if long_hint:
                obs = long_hint + "\n\n" + obs
            if not article_mode:
                if _wants_doc and not mem.get("html"):
                    obs += ("\n提醒：用户要的成品是**一篇推文**。先把正文写好交给 build_plan，"
                            "再 render_article → quality_gate → screenshot → save_article；"
                            "没出 HTML 之前不要 answer。")
                elif _wants_doc and mem.get("html") and not mem.get("_saved"):
                    obs += ("\n提醒：HTML 已经有了。看过截图就 save_article 入库，再 answer 交代结果。"
                            "不要用 list_dir/read_file 去翻运行目录，也别读 preview.html。")
                elif _wants_doc and mem.get("_saved"):
                    obs += ("\n提醒：已经入库了。现在**调 answer** 交代：标题、存到哪、"
                            "配了几张什么图、哪句是查来的、还有什么没做到。"
                            "不要去 get_article 回读自己的草稿（正文长，读回来也是截断的，"
                            "纯浪费轮次）。")
                else:
                    obs += ("\n提醒：工具结果已经在上面了。信息够了就调 answer 把结论交给用户；"
                            "不要用同一个工具反复查同一件事。")
            # 用户附的图片：先让它"知道有图"，再让它用 see_image 真看一眼。
            # 模型没有原生视觉时，直接把它当"看不见"是更诚实的做法 ——
            # 但也不能让它假装看见，所以要显式要求先调 see_image。
            atts = [u for u in (images or []) if isinstance(u, str) and u]
            if atts:
                obs += (f"\n用户附了 {len(atts)} 张图片：\n" +
                        "\n".join(f"  [图{i+1}] {u}" for i, u in enumerate(atts[:6])) +
                        "\n要基于图片内容回答/选图时，先调 see_image 看清它（url 传上面的地址）。")
                if not any(t["action"] == "see_image" for t in mem.trace):
                    obs += "\n（还没看过图 —— 不要凭空描述图片内容）"

            # 用户附的文档（Word/PDF/Excel/PPT）：后端已经解析成文本，
            # 直接给它正文，别让它再去 read_file 猜路径。
            doc_list = [d for d in (docs or mem.get("docs") or [])
                        if isinstance(d, dict) and (d.get("text") or "").strip()]
            if doc_list:
                parts = []
                for d in doc_list[:3]:
                    t = str(d.get("text") or "")
                    parts.append(f"【附件文档：{d.get('name') or '文档'}"
                                 f"（{d.get('chars') or len(t)} 字 · {d.get('kind') or 'text'}）】\n"
                                 f"{t[:14000]}")
                obs += ("\n用户随消息发来了文档，下面是已解析的正文"
                        "（不用再 read_file；要总结就总结它，要排版就用它当原文）：\n"
                        + "\n\n".join(parts))

            # ── 思考 + 行动：让模型选一个工具 ─────────────────
            step_meta: dict = {}
            sys_prompt = CHAT_SYSTEM if not article_mode else SYSTEM
            if self._eff["note"]:
                sys_prompt = self._eff["note"] + "\n\n" + sys_prompt
            decision = await ask(self.registry, sys_prompt,
                                 obs, force_json=self.force_json,
                                 function_name="agent_assistant",
                                 temperature=self._eff["temp"],
                                 max_tokens=self._eff["tokens"],
                                 meta=step_meta, timeout=120)
            # 模型调用本身失败（网关抖/限流）→ 重试一次；再失败就走降级收尾，
            # 不能让一次 429 把已经做出来的半成品丢掉。
            if decision.get("name") is None and decision.get("error"):
                session.append("agent/retry", turn=guard.turn,
                               why=str(decision.get("error"))[:80])
                decision = await ask(self.registry, sys_prompt,
                                     obs, force_json=self.force_json,
                                     function_name="agent_assistant",
                                     temperature=self._eff["temp"],
                                     max_tokens=self._eff["tokens"],
                                     meta=step_meta, timeout=120)
                if decision.get("name") is None and decision.get("error"):
                    session.stop_with("model_failed",
                                      detail=str(decision.get("error"))[:120])
                    break
            # 决策本身也是钱：以前只记工具 cost，通用模式全是 0 元工具，
            # 面板上显示"花了 0 元" = 假账。按 token 估一笔（4 元/百万 token）。
            _u = step_meta.get("usage") or {}
            _tok = int(_u.get("total_tokens") or 0)
            guard.charge(_tok * 4e-6 if _tok else 0.005)
            name = decision.get("name")
            args = dict(decision.get("args") or {})
            session.append("agent/decide", turn=guard.turn,
                           choice=name, mode=decision.get("mode"),
                           observation=obs[:300])

            # 通用模式下模型可能直接给结论（没调 answer）；当文本收下，别丢掉
            if not article_mode and name in (None, "done"):
                said = (decision.get("raw") or "").strip()
                if said and name is None:
                    mem.set("answer", said[:2000])
                    mem.record_step(guard.turn, "直接作答", "answer", "ok")
                    session.append("agent/done", turn=guard.turn)
                    break

            # 代码强推标准四步（结构→渲染→闸门→看图）：
            # 这四步是确定性的，不该让模型决定要不要做 —— 实测它会随机
            # 选 done 或反复选 build_plan，浪费预算还走不完流程。
            # 只有四步都走完后，才把控制权真正交给模型去"看图改稿"。
            need = None
            # 从零写一篇的收尾三连（渲染→闸门→截图）跟 article 模式一样是确定性的：
            # 结构一旦出来，就别再让模型自己挑下一步 —— 实测它会反复重调 build_plan
            # （命中缓存不花钱，但轮次耗光了，一篇 HTML 都没出来）。
            # 但要给"配图"留 3 轮：计划一出来就硬压 render，会把 web_images 挤掉，
            # 出来的是 4 个空心图位（第一次实测就这样）。
            _grace = 4
            _plan_turn = int(mem.get("_plan_turn") or 0)
            _ready_render = mem.get("raw_plan") and (
                guard.turn - _plan_turn >= _grace or mem.get("picked_images"))
            if article_mode or (_wants_doc and _ready_render):
                if not mem.get("raw_plan"):
                    need = "build_plan"
                elif not mem.get("html"):
                    need = "render_article"
                elif mem.get("contrast_after") is None:
                    need = "quality_gate"
                elif not any(t["action"] == "screenshot" for t in mem.trace):
                    need = "screenshot"
                elif _wants_save and not mem.get("_saved"):
                    need = "save_article"
            if need:
                if name != need:
                    mem.record_step(guard.turn, f"标准流程强制 {need}（模型选了 {name}）",
                                    need, "forced")
                name = need
                args = {
                    "build_plan": {"article": article or mem.get("article") or ""},
                    "render_article": {"raw_plan": mem.get("raw_plan") or "",
                                       "article": article or mem.get("article") or "",
                                       "image_urls": images or mem.get("picked_images") or []},
                    "quality_gate": {"html": mem.get("html") or ""},
                    "screenshot": {"html": mem.get("html") or "", "out_dir": workdir},
                    "save_article": {"title": mem.get("article_title") or "AI 生成的推文",
                                     "html": mem.get("html") or "", "status": "draft"},
                }[need]

            if not name or name == "done":
                mem.record_step(guard.turn, "完成", "done", "交付")
                session.append("agent/done", turn=guard.turn)
                break

            # 从零写一篇：分段落稿（单步 token 有限，整篇一次交会被截断）
            if name == "draft":
                piece = str(args.get("text") or "").strip()
                if len(piece) < 20:
                    mem.record_step(guard.turn, "正文太短，要求重写", "draft", "empty")
                    last_result = {"ok": False,
                                   "error": "这一段太短（<20 字），把正文写完整再交"}
                    continue
                cur = (mem.get("article") or "").strip()
                if args.get("append") and cur:
                    cur = cur + "\n\n" + piece
                else:
                    cur = piece
                mem.set("article", cur)
                if args.get("title") and not mem.get("article_title"):
                    mem.set("article_title", str(args["title"])[:80])
                last_result = {"ok": True, "chars": len(cur),
                               "parts": cur.count("\n\n") + 1,
                               "title": mem.get("article_title") or "",
                               "next": "正文够了就 build_plan（它会自动用这份正文）"}
                mem.record_tool("draft", args, last_result)
                mem.record_step(guard.turn, f"写正文（{len(piece)} 字）", "draft", "ok")
                session.append("tool/call", tool="draft", chars=len(piece))
                session.append("tool/result", tool="draft", ok=True, chars=len(cur))
                outcomes.append({"tool": "draft", "ok": True, "chars": len(cur)})
                continue

            # 通用模式的终点：模型把给人看的结论交给 answer，循环即收束
            if name == "answer":
                text = str(args.get("text") or "").strip()
                if not text:
                    # 模型有时只发一个空 answer（原生 tool_calls 参数为空）。
                    # 当成"还没说完"，让它重来；兜底总结会接住轮次耗尽的情况。
                    mem.record_step(guard.turn, "空答案，要求重写", "answer", "empty")
                    session.append("agent/answer_empty", turn=guard.turn)
                    continue
                mem.set("answer", text[:4000])
                mem.record_step(guard.turn, "给出结论", "answer", "ok")
                session.append("agent/answer", turn=guard.turn, chars=len(text))
                break

            # 自动注入原始输入：模型不必（也不该）把整篇文章复制进工具参数
            if name == "build_plan":
                # 从零写一篇时，正文是模型自己写的 —— 存进记忆，后面渲染/重渲染
                # 和保真校验都用这份，别让它每步重贴一遍（又贵又容易走样）。
                own = str(args.get("article") or "").strip()
                if own and own != (article or "").strip():
                    mem.set("article", own)
                args.setdefault("article", article or mem.get("article") or "")
                if not str(args.get("article") or "").strip():
                    # 模型给了空串也要补上（setdefault 不管空串）
                    args["article"] = mem.get("article") or ""
            if name == "render_article":
                args.setdefault("raw_plan", mem.get("raw_plan") or last_result.get("raw_plan") or "")
                args.setdefault("article", article or mem.get("article") or "")
                if not str(args.get("article") or "").strip():
                    args["article"] = mem.get("article") or ""
                args.setdefault("image_urls", images or mem.get("picked_images") or [])
            if name in ("quality_gate", "audit_layout", "screenshot", "vision_review",
                        "save_article"):
                args.setdefault("html", mem.get("html") or last_result.get("html") or "")
            if name == "save_article" and not str(args.get("title") or "").strip():
                args["title"] = mem.get("article_title") or "AI 生成的推文"
            if name in ("screenshot", "vision_review") and workdir:
                args.setdefault("out_dir", workdir)

            tool = self.registry.get(name)
            if not tool:
                last_result = {"ok": False, "error": f"未知工具 {name}"}
                continue

            # 用户这一轮已经明确点头（"同意/装吧/确认执行"）：exec 组工具自动带
            # confirm=true，不用模型再问一遍。只作用于执行类工具，且提示词要求
            # 只做上一轮问过的那件事。
            if (self.approved and getattr(tool, "group", "") == "exec"
                    and "confirm" in tool.params and not args.get("confirm")):
                args["confirm"] = True

            # 「先问再做」：本轮已经被判 need_confirm 的命令，模型不许自己补
            # confirm=true 接着跑 —— 用户还没说话。等下一轮用户回"可以"，
            # 新的 AgentCore 里 pending 是空的，才会真正执行。
            if args.get("confirm") and _confirm_key(name, args) in self._pending_confirm:
                last_result = {"ok": False, "_confirm_blocked": True,
                               "error": "这条命令还没得到用户同意。不要自己补 "
                                        "confirm=true；用 answer 把要跑什么、为什么、"
                                        "会改什么说清楚，等用户下一轮明确同意。"}
                mem.record_step(guard.turn, "自己补确认，拦下", name, "blocked")
                session.append("tool/call", tool=name, blocked=True, confirm=True)
                session.append("tool/result", tool=name, ok=False)
                continue

            # ── 护栏：缓存 / 预算 / 死循环 ────────────────────
            # 短时缓存（sysinfo / check_port 这类）：几秒内重复问，回放上次结果。
            # 模型会 A→B→A 来回查，最后被护栏挡住时反而把数据弄丢了；
            # 回放一份稳定的结果比"再执行一次再拒绝"更有用。
            _ttl = float(getattr(tool, "ttl", 0) or 0)
            if _ttl:
                _tk = hash_call(name, args)
                _got = self._ttl.get(_tk)
                if _got and (time.monotonic() - _got[0]) < _ttl:
                    last_result = dict(_got[1])
                    last_result["_cached"] = True
                    last_result["_age_s"] = round(time.monotonic() - _got[0], 1)
                    last_result["note"] = "几秒内刚查过，环境没变；用这份结果继续，别再查"
                    absorb(name, last_result, args)
                    mem.record_tool(name, args, last_result)
                    mem.record_step(guard.turn, "几秒内查过，回放上次结果", name, "cached")
                    session.append("tool/call", tool=name, cached=True)
                    session.append("tool/result", tool=name, ok=True, cached=True)
                    outcomes.append({"tool": name, "ok": True, "cached": True,
                                     "result": json.dumps(
                                         {k: v for k, v in last_result.items()
                                          if not str(k).startswith("_")},
                                         ensure_ascii=False, default=str)[:1200]})
                    continue

            # 幂等工具按"工具名"缓存：模型换个参数重调 build_plan 也直接回灌
            # 第一次的结果 —— 省钱，也防绕圈（实测 Agent 会重试 3 次）。
            # 只认 **args 级**缓存（hash_call(name,args)）。以前这里还按
            # "工具名"命中 `_done_tools`：同一次运行里只要跑成功过一次
            # render_article，后面换 theme 重渲染永远拿回第一版 HTML；
            # build_plan 失败后清结构重出，也照样拿回同一份坏 plan。
            hit = guard.cached(name, args) if getattr(tool, "cache", True) else None
            if hit is not None:
                last_result = dict(hit)
                last_result["_cached"] = True
                absorb(name, last_result, args)
                mem.record_tool(name, args, last_result)
                mem.record_step(guard.turn, "命中缓存，不重复花钱", name, "cached")
                session.append("tool/call", tool=name, cached=True)
                session.append("tool/result", tool=name, ok=True, cached=True)
                outcomes.append({"tool": name, "ok": True, "cached": True,
                                 "result": json.dumps(
                                     {k: v for k, v in last_result.items()
                                      if not str(k).startswith("_")},
                                     ensure_ascii=False, default=str)[:1200]})
                # 缓存命中也算"原地打转"：同一个工具连撞两次缓存就说明模型
                # 信息早就够了却不肯收尾（实测会一直 list_articles 到轮次耗尽）
                if name == cache_streak_name:
                    cache_streak += 1
                else:
                    cache_streak_name, cache_streak = name, 1
                if cache_streak >= 2:
                    session.append("agent/stall", turn=guard.turn, tool=name)
                    break
                continue

            ok, why = guard.check(name, args, tool.cost)
            if not ok:
                last_result = {"ok": False, "error": why, "_guard": True}
                mem.record_step(guard.turn, why, name, "blocked")
                session.append("tool/call", tool=name, blocked=True)
                if getattr(guard, "last_block_soft", False):
                    # 只是"这个工具别再用"：回灌原因，让它换一条路继续干活。
                    # 以前这里直接 break，把整篇文章的任务一起判死了。
                    session.append("tool/result", tool=name, ok=False, soft=True)
                    if name == soft_name:
                        soft_n += 1
                    else:
                        soft_name, soft_n = name, 1
                    if soft_n >= 3:
                        session.stop_with("blocked",
                                          detail=f"{name} 连续 3 次被护栏拒绝：{why}")
                        break
                    continue
                session.stop_with("blocked", detail=why)
                break

            # 破坏性工具要人确认（当前内置工具没有，预留）
            if tool.confirm:
                last_result = {"ok": False, "error": f"工具 {name} 需要人确认", "_confirm": True}
                break

            # ── 行动：执行工具，结果回灌 ──────────────────────
            session.append("tool/call", tool=name, args=_safe_args(args))
            result = await self.registry.execute(name, args)
            session.append("tool/result", tool=name, ok=bool(result.get("ok")),
                           ms=result.get("_ms"))
            if result.get("need_confirm"):
                self._pending_confirm.add(_confirm_key(name, args))
            guard.remember(name, args, result,
                           cache=getattr(tool, "cache", True))
            guard.charge(tool.cost)
            last_result = result
            if _ttl and result.get("ok"):
                self._ttl[hash_call(name, args)] = (time.monotonic(), dict(result))
            mem.record_tool(name, args, result)
            if result.get("ok") and name in ("build_plan", "quality_gate", "render_article"):
                done = list(mem.state.get("_done_tools", []))
                if name not in done:
                    done.append(name)
                mem.set("_done_tools", done)
                mem.set("tool_" + name, dict(result))

            absorb(name, result, args)

            mem.record_step(guard.turn, f"调用 {name}", name,
                            "ok" if result.get("ok") else str(result.get("error"))[:80])
            outcomes.append({"tool": name, "ok": bool(result.get("ok")),
                             "result": json.dumps(
                                 {k: v for k, v in result.items()
                                  if not str(k).startswith("_")},
                                 ensure_ascii=False, default=str)[:1200]})

            # ── 自愈①：渲染失败 = 结构 JSON 不可用（缺字段/混进说明文字）。
            # 清掉结构重出一次；第二次还失败就不再烧钱，交给兜底交付半成品。
            if name == "render_article" and not result.get("ok") and render_fix_tries < 1:
                render_fix_tries += 1
                mem.set("raw_plan", "")
                mem.record_step(guard.turn, "渲染失败 → 重出结构（自愈）", "build_plan", "heal")
                session.append("agent/self_heal", turn=guard.turn,
                               why=str(result.get("error"))[:100], action="rebuild_plan")

            _write_state(state_path, mem, guard,
                         {"turn": guard.turn, "last": name, "mode": self.mode})

        # ── 收尾：没交答案就补一段人话 ────────────────────────
        # 模型有时把"该说结论了"理解成"再查一次"，轮次耗尽时用户什么都拿不到。
        # 通用模式：用已产生的工具结果补一次不调工具的回答；
        # 做推文模式：用体检数字拼一句（不再花钱调模型）。
        if not mem.get("answer"):
            if self.mode == "auto":
                try:
                    mem.set("answer", await self._final_answer(mem, outcomes))
                    session.append("agent/answer", turn=guard.turn,
                                   chars=len(mem.get("answer") or ""), fallback=True)
                except Exception as e:
                    session.append("agent/answer_failed", error=str(e)[:120])
            elif mem.get("html"):
                mem.set("answer", self._delivery_note(mem))

        # ── 收尾：事件日志落盘 + 长期记忆 ────────────────────
        session.append("turn/end", turn=guard.turn,
                       reason=(session.stopped or {}).get("reason") or "completed")
        session_path = ""
        if workdir:
            session_path = os.path.join(workdir, "agent_session.json")
            try:
                session.save(session_path)
            except Exception:
                session_path = ""
        if mem.get("consistency") is not None and mem.get("design"):
            self.long.remember("layout", "design_state",
                               mem.get("design"), score=1.0)
        # 跨任务记忆：这次干了什么、花了多少、成没成（下次打开能看见"上次做过"）
        try:
            self.long.remember_run(
                goal, mode=self.mode, steps=len(mem.trace),
                cost=guard.spent, ok=bool(mem.get("html") or mem.get("answer")),
                tools=[o["tool"] for o in outcomes],
                error=(session.stopped or {}).get("reason") or "")
        except Exception:
            pass
        # 用户明说的偏好直接记成长期事实（"以后标题都用三段式"这类）。
        # 必须排除问句 —— 实测"我让你记住的偏好是什么？"会被当成偏好记下来，污染记忆。
        try:
            _kw = ("记住", "以后", "每次", "习惯", "不要再", "统一用", "下次")
            _ask = ("？", "?", "什么", "吗", "怎么", "哪些", "为什么", "是否", "还记")
            _is_ask = any(q in goal for q in _ask)
            if (4 < len(goal) < 300 and not _is_ask
                    and any(k in goal for k in _kw)):
                self.long.remember_fact(goal)
        except Exception:
            pass
        _write_state(state_path, mem, guard,
                     {"turn": guard.turn, "done": True, "mode": self.mode,
                      "html_chars": len(mem.get("html") or "")})

        return {
            "ok": True,
            "goal": goal,
            "html": mem.get("html") or "",
            "answer": mem.get("answer") or "",
            "state": mem.state,
            "trace": mem.trace,
            "guard": guard.status(),
            "steps": len(mem.trace),
            "session": session.timeline(),
            "session_path": session_path,
            "stopped": session.stopped,
        }

    @staticmethod
    def _delivery_note(mem: TaskMemory) -> str:
        """做推文的交付说明，用体检数字拼，不再调模型。"""
        bits = ["推文已排好，可直接发公众号。"]
        n = mem.get("sections")
        if n:
            bits.append(f"· 结构：{n} 章")
        fd = mem.get("fidelity")
        if fd is not None:
            bits.append(f"· 保真度 {fd}")
        if mem.get("font_sizes"):
            bits.append(f"· 字号 {mem.get('font_sizes')} 档")
        if mem.get("contrast_after") is not None:
            bits.append(f"· 对比度遗留 {mem.get('contrast_after')} 处")
        if mem.get("wechat_issues"):
            bits.append(f"· 微信兼容 {len(mem.get('wechat_issues') or [])} 条")
        return "\n".join(bits)

    @classmethod
    async def resume(cls, workdir: str, *, budget: float = 1.0,
                     max_turns: int = 8, mode: str = "",
                     effort: str = "standard") -> dict:
        """从 data/agent_runs/<id>/state.json 接着跑（超时/断线/服务重启后的急救入口）。"""
        p = os.path.join(workdir, "state.json")
        if not os.path.isfile(p):
            raise FileNotFoundError("没有检查点，无法续跑")
        d = json.load(open(p, encoding="utf-8"))
        task = d.get("task") or {}
        agent = cls(budget=budget, max_turns=max_turns,
                    mode=mode or (d.get("mode") or "article"),
                    effort=effort)
        return await agent.run(task.get("goal") or "", workdir=workdir,
                               resume_state=d, history=d.get("history") or None)

    async def _final_answer(self, mem: TaskMemory, outcomes: list[dict]) -> str:
        """兜底总结：只给工具结果，不给工具，逼模型用人话收尾。"""
        from services.ai_service import AiService
        facts = "\n".join(f"[{o['tool']}] {o['result']}" for o in outcomes[-4:]) or "（没有工具结果）"
        user = (f"用户的目标：{mem.goal}\n\n"
                f"你调用工具得到的结果：\n{facts[:4000]}\n\n"
                "用中文直接回答用户：能做什么/发现了什么/下一步建议什么。"
                "要点式短句，不超过 200 字，不要输出 JSON，不要复述工具名。")
        text = await AiService.chat_deepseek(
            "你是 Content Studio 的工作室助手，说话简短、只讲结论。",
            user, temperature=0.3, timeout=60,
            extra_params={"max_tokens": 600})
        return (text or "").strip()
