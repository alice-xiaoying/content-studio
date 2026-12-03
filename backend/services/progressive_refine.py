# -*- coding: utf-8 -*-
"""渐进式细化（第 76 批）：像 AI 画图一步步变清晰，不是重写。

用户的原话
----------
"AI 跑一次设计并不能完整把它自己所说的设计跑得很完整，需要多轮次往上添加。
 重新书写是不对的，我想要的是**修改而不是重做**，就好比 AI 生成图片一步步变清晰。"

上一轮我做错了什么
------------------
上一轮把审查意见塞回"重新出结构 JSON"的 prompt —— 那还是重做，只是带了提示。
这里改成真正的增量：

    design = {}                      # 累积的视觉状态，只增不重写
    for round in 1..N:
        html = build(raw_plan, theme, token_overrides=design)   # 结构永远同一份
        delta = AI 看 html + 体检报告 → "这一轮再改什么"        # 只给差异
        design.merge(delta)          # 累积，不覆盖整个状态
    最终返回最后一轮 html

类比 AI 画图：每一步都在同一个 latent 上去噪，不是每一步重新画一张。

三条铁律
--------
1. **结构不动**：raw_plan 从头到尾只 parse 一次的结果，不重出、不改段数、不改文字。
2. **AI 只给 delta**：prompt 明确"不要描述完整设计，只说这一轮再加/再改哪一处"。
3. **白名单 + 校验**：只接受视觉键；非法值丢弃；失败不阻塞（返回上一轮产物）。
"""
from __future__ import annotations

import json
import os
import re
import time

from services import skeleton_build as SB
from services import typography as TY

# 可累积的视觉键（AI 只能在这些上做增量）
VISUAL_KEYS = {
    "_frame": {"hair", "double", "mat", "offset", "board", "film",
               "polaroid", "sleeve", "none"},
    "_breath": {"dots", "palette", "en"},
    "_head_family": {"ghost", "tab", "hanzi"},
    "_section_frame": {True, False, "true", "false"},
}

PROMPT = """你在做公众号排版的**渐进细化**。这是一张已经生成的版面，你要像修图一样一步步让它变清晰 —— **只说这一轮再改哪一处，不要重新描述整套设计**。

当前是第 {round} / {total} 轮。
已经做过的修改（不要重复提）：{applied}

体检报告（硬指标由代码算，不用你数）：
{report}

结构摘要：
{summary}

只输出 JSON：{{"next":{{"视觉键":"新值"}},"why":"一句话说这轮为什么改这个","done":true或false}}

`next` 里只能出现这些视觉键和值：
- _frame: hair / double / mat / offset / board / film / polaroid / sleeve / none（单图框纸）
- _breath: dots / palette / en（章末收气零件）
- _head_family: ghost / tab / hanzi（章头家族）
- _section_frame: true / false（整章细线外框）

硬规则：
1. **每轮最多改 1 个键** —— 一次加太多就像重做，不像逐步显影。
2. 已经改过的键不要再改（看 applied）。没问题就给 `{{"next":{{}},"why":"已达标","done":true}}`。
3. 不许改正文、章节数、标题、颜色、图片 —— 那些不在允许范围。
4. why 用中文，≤20 字。
"""


class Design:
    """累积的视觉状态。只增不重写。"""

    def __init__(self):
        self.state: dict = {}
        self.history: list[dict] = []

    def merge(self, delta: dict) -> list[str]:
        """只接受白名单键 + 合法值，返回实际改了什么。"""
        applied = []
        for k, v in (delta or {}).items():
            if k not in VISUAL_KEYS:
                continue
            allowed = VISUAL_KEYS[k]
            if k == "_section_frame":
                v = True if str(v).lower() == "true" else False
            elif v not in allowed:
                continue
            if k in self.state and self.state[k] == v:
                continue
            self.state[k] = v
            applied.append(f"{k}={v}")
        if applied:
            self.history.append({"round": len(self.history) + 1, "changes": applied})
        return applied

    def applied_text(self) -> str:
        if not self.history:
            return "（还没有，这是第一轮）"
        return "；".join("、".join(h["changes"]) for h in self.history)


def _audit(html: str, rep: dict, plan: dict) -> dict:
    fs = set(re.findall(r"font-size:\s*([\d.]+)px", html))
    secs = plan.get("sections") or []
    ens = [str(s.get("en") or "").strip() for s in secs]
    pats = [b.get("pattern") for s in secs for b in (s.get("blocks") or [])
            if b.get("type") == "gallery"]
    return {
        "章节数": len(secs),
        "字号档数": len(fs),
        "一致性分": rep.get("consistency"),
        "保真率": (rep.get("fidelity") or {}).get("rate"),
        "图组版式": pats,
        "破图路径": html.count("/uploads/"),
        "章头重复": len(secs) >= 3 and len(set(x for x in ens if x)) <= 1,
    }


def _summary(plan: dict) -> str:
    secs = plan.get("sections") or []
    lines = [f"标题：{plan.get('title') or ''}", f"章节数：{len(secs)}"]
    for s in secs:
        types = [b.get("type") for b in (s.get("blocks") or [])]
        lines.append(f"  {s.get('no')} {s.get('title')} 块={'/'.join(types)}")
    return "\n".join(lines)


VISION_PROMPT = """你看着一张公众号推文的**截图**（可能分几屏）。请直接看图判断版面问题，不要猜。

只输出 JSON：
{{"issues":["看到的问题1","问题2"],"next":{{"视觉键":"新值"}},"done":true或false}}

看这几件事：
1. 有没有破图（加载失败的小图标）？
2. 章头/正文卡/图组的样式是否全篇统一？有没有某一段突然换了画法？
3. 白卡和底色的对比够不够？看起来"胖"还是"瘦"？
4. 图组有没有裁切、错位、压字？
5. 整体像不像一份正经推文，还是像 AI 拼的模板？

`next` 只能出现一个键（每次只改一处，像修图一步步来）：
- _frame: hair / double / mat / offset / board / film / polaroid / sleeve / none
- _breath: dots / palette / en
- _head_family: ghost / tab / hanzi
- _section_frame: true / false

已经做过的改动（不要再提）：{applied}
全是中文回答，issues 每条≤20字。没问题就 next 空对象、done=true。
"""


async def _vision_delta(html: str, workdir: str, applied: str,
                        meta: dict | None) -> dict:
    """把当前产出渲染成截图，交给视觉模型看，返回 (issues, delta)。"""
    import subprocess
    import glob as _glob
    node = r"D:\content-studio\frontend\render_slices.mjs"
    prefix = os.path.join(workdir, "slice")
    for f in _glob.glob(prefix + "_*.png"):
        try:
            os.remove(f)
        except Exception:
            pass
    try:
        r = subprocess.run(["node", node, os.path.join(workdir, "preview.html"),
                            prefix, "1500"],
                           capture_output=True, text=True, timeout=60)
        info = json.loads(r.stdout.strip().splitlines()[-1])
        paths = info.get("paths") or []
        if not paths:
            return {"error": "截图失败：" + r.stderr[:120]}
    except Exception as e:
        return {"error": f"截图异常：{e}"}

    from services.ai_service import AiService
    text = await AiService.chat_with_vision(
        system_prompt="你是严格的公众号排版审图员，只输出 JSON。",
        user_message=VISION_PROMPT.format(applied=applied),
        images=paths, meta=meta)
    if not text or text.startswith("["):
        return {"error": "视觉模型未返回有效判断：" + str(text)[:80]}
    try:
        m = re.search(r"\{[\s\S]*\}", text)
        obj = json.loads(m.group(0)) if m else {}
    except Exception:
        return {"error": "视觉返回非法 JSON"}
    return {"issues": [str(x)[:40] for x in (obj.get("issues") or [])][:3],
            "next": obj.get("next") or {}, "done": bool(obj.get("done")),
            "slices": len(paths)}


async def run(raw_plan: str, tokens: dict, *, article: str = "",
              theme: dict | None = None, images: list | None = None,
              deco: str = "auto", seed: int = 0,
              rounds: int = 3, ai_enabled: bool = True,
              meta: dict | None = None,
              vision: bool = False, workdir: str = "") -> tuple[str, dict, Design]:
    """渐进迭代。返回 (最终 html, 最终 rep, design)。

    ai_enabled=False 时只跑第 1 轮（等价原来的单次生成）。
    """
    design = Design()
    last_html, last_rep = "", {}
    trace = []

    for i in range(1, max(1, rounds) + 1):
        # 结构永远来自同一份 raw_plan —— 不重出 JSON
        html, rep = SB.build(raw_plan, tokens, article=article, deco=deco,
                             seed=seed, images=images, theme=theme,
                             token_overrides=dict(design.state))
        if rep.get("error"):
            break
        last_html, last_rep = html, rep
        audit_html, _ = TY.normalize(html)  # 审查看"出厂后"
        audit = _audit(audit_html, rep, rep.get("plan") or {})
        trace.append({"round": i, "audit": audit,
                      "state": dict(design.state)})

        if not ai_enabled or i >= rounds:
            break

        if vision and workdir:
            # 第 76 批下半：让 AI 真正"看见"自己做出来的版面。
            # 先把本轮产出写成可渲染页，再切图喂给视觉模型判断。
            page = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
                    '<style>body{margin:0;background:#EDEDED}'
                    '#wx{width:640px;margin:0 auto;font-family:"PingFang SC",sans-serif;}'
                    '</style></head><body><div id="wx">' + html +
                    '</div></body></html>')
            try:
                open(os.path.join(workdir, "preview.html"), "w",
                     encoding="utf-8").write(page)
            except Exception:
                pass
            obj = await _vision_delta(html, workdir, design.applied_text(), meta)
            if obj.get("error"):
                trace[-1]["vision_error"] = obj["error"]
        else:
            from services.ai_service import AiService
            user = PROMPT.format(round=i, total=rounds,
                                 applied=design.applied_text(),
                                 report=json.dumps(audit, ensure_ascii=False),
                                 summary=_summary(rep.get("plan") or {}))
            try:
                raw = await AiService.chat_deepseek(
                    "你是严谨的排版修图师，只输出 JSON，不解释。", user,
                    temperature=0.3, timeout=60, deadline=None,
                    meta=meta or {}, extra_params={"max_tokens": 1024},
                )
                m = re.search(r"\{[\s\S]*\}", raw or "")
                obj = json.loads(m.group(0)) if m else {}
            except Exception as e:
                trace[-1]["error"] = str(e)
                break

        applied = design.merge(obj.get("next") or {})
        trace[-1]["delta"] = applied
        trace[-1]["why"] = str(obj.get("why") or "")[:40]
        if obj.get("issues"):
            trace[-1]["vision_issues"] = obj["issues"]
        if obj.get("done") is True or not applied:
            break

    last_rep["trace"] = trace
    last_rep["design_state"] = dict(design.state)
    return last_html, last_rep, design
