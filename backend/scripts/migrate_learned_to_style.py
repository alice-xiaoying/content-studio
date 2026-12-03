# -*- coding: utf-8 -*-
"""一次性迁移：旧「学习库」(learned_templates.json) → 新「风格库」(style_profiles/)

为什么迁
--------
旧学习库是**让 AI 用文字描述版式**（"段落节奏紧凑/信息层级清晰"），新的风格库是
**用版式编译器量出来**（组件分布、参数区间、骨架共识）。两套并存就是用户说的"冗余"。
但旧库里有两样东西新的没有，必须带过来、不能丢：

  1. **文字画像**（title_style / writing_style / structure / opening_formula / closing_formula）
     —— 这是 AI 写作时要用的"语气与套路"，编译器量不出语气；
  2. **真实组件 HTML**（components_html，逐块保真）—— 旧库攒下来的可复用组件。

迁移策略（不造假数据）
--------------------
· 能抓到原文（source_url 还有效）→ 用编译器**真重学**一份版式画像（base/consensus 都是量出来的），
  再把旧文字画像挂到 voice.prose、组件挂到 assets.components。
· 抓不到 → 只迁 voice（facets 里仅 voice 打开），并在 `legacy.degraded` 里写明原因。
  compose 对"只勾 voice"的画像等于只读不排版（不会用假版式去动用户文章）。

幂等：目标 profile id 固定为 `legacy-<旧id>`，已存在则跳过（--force 覆盖）。

用法：
    python scripts/migrate_learned_to_style.py            # 干跑，只打印计划
    python scripts/migrate_learned_to_style.py --apply    # 真跑（先自动备份旧 JSON）
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DATA_DIR                      # noqa: E402
from services import style_library as lib        # noqa: E402

SRC = DATA_DIR / "learned_templates.json"
ARCHIVE = DATA_DIR / "_archive"

# 新版能真正生效的维度（motion 无语料、voice 不参与渲染但画像有用）
LEARN_FACETS = ["color", "typography", "layout", "skeleton"]


def _load_old() -> list:
    if not SRC.exists():
        return []
    try:
        with open(SRC, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception as e:
        print(f"[!] 读旧库失败：{e}")
        return []


def _prose_of(t: dict) -> dict:
    """旧条目的文字画像 → voice.prose（只保留有内容的字段）"""
    keys = ("title_style", "writing_style", "structure", "structure_model",
            "layout", "opening_formula", "closing_formula", "adaptation")
    out = {}
    for k in keys:
        v = (t.get(k) or "").strip()
        if v:
            out[k] = v
    return out


async def _refetch(url: str):
    """抓原文（失败返回 None，不抛）"""
    if not url:
        return None
    try:
        from routes.contentcraft import fetch_wechat_raw
        title, content, _bg = await asyncio.wait_for(fetch_wechat_raw(url), timeout=45)
        if content and len(content) > 200:
            return title or "", content
    except Exception as e:
        print(f"    · 抓取失败：{type(e).__name__}: {str(e)[:90]}")
    return None


async def _migrate_one(t: dict, apply: bool, force: bool) -> str:
    old_id = str(t.get("id") or "")
    pid = f"legacy-{old_id}"
    name = (t.get("name") or "未命名").strip()[:40]
    prose = _prose_of(t)
    comps = t.get("components_html") or []

    if lib.get(pid) and not force:
        return f"跳过（已存在 {pid}）"

    fetched = await _refetch(t.get("source_url") or "")
    print(f"  · {name}  组件 {len(comps)} 个  原文={'抓到' if fetched else '抓不到'}")

    if not apply:
        return "干跑：将建 " + pid

    if fetched:
        title, content = fetched
        m = lib.learn(name, [(title or name, content)], LEARN_FACETS, pid=pid)
        # 把旧库的文字画像**合并**进 voice 维度。
        # 必须 merge 不能整体替换：replace 会把 build_profiles 量出来的
        # title_len/para_len/symbols 一起冲掉，voice_hint 就只剩一句空话。
        v = m.setdefault("model", {}).setdefault("facets", {}).setdefault("voice", {})
        v["prose"] = prose
        m.setdefault("facets", {})["voice"] = True
        # 只有 1 篇 → "结构稳定度" 必然 1.0（自己匹配自己），报出去是骗人的
        m["model"]["_stability"] = None
        m["legacy"] = {"from": "learned_templates.json", "old_id": old_id,
                       "learn_count": t.get("learn_count"),
                       "created_at": t.get("created_at"),
                       "single_doc": True,
                       "note": "由旧学习库的单篇文章迁移而来：版式参数是这一篇的真实测量值，"
                               "但没有跨篇共识 —— 想让它当骨架用，请再喂 2 篇以上同类文章（追加学习）。",
                       "migrated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        if comps:
            m.setdefault("assets", {})["components"] = comps
        # 保留旧库里的主色，方便"学配色"时有参照
        try:
            colors = ((t.get("tokens") or {}).get("colors") or {})
            if colors:
                m["legacy"]["tokens_colors"] = colors
        except Exception:
            pass
        lib.save(m)
        return f"已建 {pid}（编译器重学，{len(m.get('sources') or [])} 篇）"

    # 抓不到 → 只迁 voice，显式标记降级，绝不伪造版式
    model = {
        "id": pid,
        "name": name,
        "created_at": t.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "facets": {"color": False, "typography": False, "layout": False,
                   "skeleton": False, "motion": False, "voice": True},
        "facets_meta": {},
        "sources": [{"label": "旧学习库", "chars": 0,
                     "title": t.get("source_title") or ""}],
        "model": {"base": {}, "consensus": {}, "_stability": None, "_kinds": {},
                  "facets": {"voice": {"title_len": {}, "para_len": {},
                                       "symbols": {}, "prose": prose}}},
        "motion": {"keyframes": {}, "count": 0},
        "assets": {"by_role": {}, **({"components": comps} if comps else {})},
        "stats": {"docs": 0, "units": 0},
        "legacy": {"from": "learned_templates.json", "old_id": old_id,
                   "degraded": "原文已抓不到，只迁了文字画像与组件，版式需重新喂样本",
                   "created_at": t.get("created_at"),
                   "migrated_at": time.strftime("%Y-%m-%d %H:%M:%S")},
    }
    lib.save(model)
    return f"已建 {pid}（降级：仅文字画像 + {len(comps)} 个组件）"


async def main(apply: bool, force: bool):
    items = _load_old()
    print(f"旧学习库：{SRC}  条目 {len(items)} 条")
    if not items:
        print("没有可迁移的数据。")
        return

    if apply and SRC.exists():
        ARCHIVE.mkdir(parents=True, exist_ok=True)
        dst = ARCHIVE / f"learned_templates.{time.strftime('%Y%m%d-%H%M%S')}.json"
        shutil.copy2(SRC, dst)
        print(f"已备份旧库 → {dst}")

    for t in items:
        print(await _migrate_one(t, apply, force))

    if apply:
        print("\n提示：旧库文件**保留未删**（可回滚）。确认新风格库无异常后，")
        print("      再手动删除 data/learned_templates.json* 或依赖迁移脚本归档。")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv, "--force" in sys.argv))
