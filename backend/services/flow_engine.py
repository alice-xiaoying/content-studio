# -*- coding: utf-8 -*-
"""P6 生图工作台 · 可组合壳（P6-4）：模块库 + 串联流程缝接引擎。

定位（2026-10-24 与用户定稿的平衡原则）：
- 模块 = 一块验证过的节点子图 + 类型化输入/输出契约 + 参数声明。
  切分粒度按**用户意图**（"去背景""放大"），不按节点——一个意图=一个模块，
  内部再多的节点也被契约包掉；接口留可调参数，所以不是傻瓜模式。
- 流程 = 模块实例按顺序串联（线性链）。缝接=把上游输出引用写进下游输入 slot，
  缝完是一份完整 API prompt ⇒ 执行链路 100% 复用 workflow_engine（提交/轮询/落图库）。

数据面（与 P6-1 同构、互不影响）：
- 模块种子 backend/modules/<id>.json → data/modules/<id>.json（只增不覆盖）
- 流程种子 backend/flows/<id>/ → data/flows/<id>/（同上）

缝接规则（设计决策）：
1. 节点 ID 命名空间化：`{实例id}_{原节点}`（ComfyUI 节点 ID 允许下划线）。
2. 类型校验只认 image / mask / latent（conditioning/model 等内部类型不开放连线）。
3. 自动缝线：下游模板里本来就连着加载器的类型输入，若未被显式连线/bind，
   自动接"最近的上游同类型输出"——线性流 90% 情况不用手动连线。
4. bind 固定缝线在步骤里声明（如水印模块的 mask 固定接某步的图），被占用的参数从面板隐藏。
5. 被接线喂图的加载器剪掉（含参数）；未接线的加载器保留，缺值由 inject 必填校验
   报可读错——错误发生在离用户最近的那层。
6. 实例图允许分叉（一步输出喂多个下游），面板仍是线性卡片流，不做画布。
"""
import copy
import json
import re
import shutil
from pathlib import Path

from config import DATA_DIR
from services import workflow_engine as we
from services.workflow_engine import WfError

_BUILTIN_MOD_DIR = Path(__file__).resolve().parent.parent / "modules"
_BUILTIN_FLOW_DIR = Path(__file__).resolve().parent.parent / "flows"
MOD_DIR = Path(DATA_DIR) / "modules"
FLOW_DIR = Path(DATA_DIR) / "flows"

ID_RE = re.compile(r"^\w+$")
_TYPES = ("image", "mask", "latent")


def _valid_step_id(sid) -> bool:
    return isinstance(sid, str) and bool(ID_RE.match(sid))


# ── 存储：种子复制 + 读取（add-only，用户改过的不覆盖；没改的随内置升级） ───────

def _mod_hash(p: Path) -> str:
    import hashlib
    return hashlib.md5(p.read_bytes()).hexdigest()


def ensure_seeded():
    """首次启动把内置模块/流程种子复制进 data/。
    模块：用户改过的不覆盖；用户没改但内置已更新的自动升级（sidecar .seedhash 记录指纹，
    与 workflow_engine.ensure_seeded 同规则——解决默认底模/负向词这类种子迭代刷不进存量 data 的问题）。
    流程：仍只增不覆盖（流程是用户资产，改动频率低）。"""
    MOD_DIR.mkdir(parents=True, exist_ok=True)
    FLOW_DIR.mkdir(parents=True, exist_ok=True)
    copied = {"modules": [], "flows": []}
    upgraded = []
    if _BUILTIN_MOD_DIR.is_dir():
        for src in sorted(_BUILTIN_MOD_DIR.glob("*.json")):
            dst = MOD_DIR / src.name
            hp = MOD_DIR / (src.name + ".seedhash")
            src_hash = _mod_hash(src)
            if not dst.exists():
                shutil.copy2(src, dst)
                hp.write_text(src_hash, encoding="utf-8")
                copied["modules"].append(src.stem)
                continue
            recorded = hp.read_text(encoding="utf-8").strip() if hp.exists() else ""
            if not recorded:
                # 存量安装（升级机制之前落的盘）。模块目前没有用户编辑入口，
                # data/modules 只可能是旧版种子 → 直接刷成内置并记录指纹。
                shutil.copy2(src, dst)
                hp.write_text(src_hash, encoding="utf-8")
                upgraded.append(src.stem)
                continue
            if recorded != src_hash and _mod_hash(dst) == recorded:
                shutil.copy2(src, dst)
                hp.write_text(src_hash, encoding="utf-8")
                upgraded.append(src.stem)
    if upgraded:
        print(f"[flow] 内置模块已升级（用户未改）: {upgraded}")
    if _BUILTIN_FLOW_DIR.is_dir():
        for src in sorted(_BUILTIN_FLOW_DIR.iterdir()):
            if not (src.is_dir() and (src / "flow.json").exists()):
                continue
            dst = FLOW_DIR / src.name
            if not (dst / "flow.json").exists():
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src / "flow.json", dst / "flow.json")
                if (src / "meta.json").exists():
                    shutil.copy2(src / "meta.json", dst / "meta.json")
                copied["flows"].append(src.name)
    return copied


def load_module(mod_id: str) -> dict:
    safe = re.sub(r"[^\w\-\.]", "", mod_id)
    for base in (MOD_DIR, _BUILTIN_MOD_DIR):
        p = base / f"{safe}.json"
        if p.exists():
            try:
                m = json.loads(p.read_text(encoding="utf-8-sig"))
                m["id"] = safe
                return m
            except Exception as e:
                raise WfError(f"模块 {safe} 的 JSON 坏了：{e}")
    raise WfError(f"模块不存在：{mod_id}")


def list_modules() -> list[dict]:
    """模块库（面板选择器用）：契约 + 需求节点（可用性由路由层对照 object_info 标）。"""
    ensure_seeded()
    out = []
    for p in sorted(MOD_DIR.glob("*.json")):
        try:
            m = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        m["id"] = p.stem
        m["builtin"] = (_BUILTIN_MOD_DIR / p.name).exists()
        out.append(m)
    return out


def _load_flow(flow_id: str) -> tuple[dict, dict] | None:
    ensure_seeded()
    safe = re.sub(r"[^\w\-\.]", "", flow_id)
    d = (FLOW_DIR / safe).resolve()
    if not safe or safe in (".", "..") or d.parent != FLOW_DIR.resolve():
        return None
    if not (d.is_dir() and (d / "flow.json").exists()):
        return None
    meta = {}
    mp = d / "meta.json"
    if mp.exists():
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    try:
        flow = json.loads((d / "flow.json").read_text(encoding="utf-8-sig"))
    except Exception as e:
        raise WfError(f"流程 {safe} 的 JSON 坏了：{e}")
    return meta, flow


def list_flows() -> list[dict]:
    ensure_seeded()
    out = []
    for d in sorted(FLOW_DIR.iterdir()):
        if not (d.is_dir() and (d / "flow.json").exists()):
            continue
        meta = {}
        mp = d / "meta.json"
        if mp.exists():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        try:
            flow = json.loads((d / "flow.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        steps = flow.get("steps") or []
        mods = []
        try:
            mods = [load_module(s["module"]) for s in steps]
        except WfError:
            mods = mods or []
        missing = sorted({n for m in mods for n in (m.get("required_nodes") or [])})
        try:
            plan = _plan(flow)
            entry = plan["entry"]
        except WfError:
            entry = None
        out.append({**meta, "id": d.name,
                    "builtin": (_BUILTIN_FLOW_DIR / d.name).is_dir(),
                    "step_count": len(steps),
                    "step_names": [s.get("label") or m.get("name", "?")
                                   for s, m in zip(steps, mods)],
                    "entry": entry,
                    "required_nodes": missing})
    return out


def save_flow(flow_id: str, meta: dict, flow: dict):
    FLOW_DIR.mkdir(parents=True, exist_ok=True)
    d = FLOW_DIR / flow_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "flow.json").write_text(json.dumps(flow, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def delete_flow(flow_id: str) -> bool:
    safe = re.sub(r"[^\w\-\.]", "", flow_id)
    if not safe or safe in (".", ".."):
        return False
    if (_BUILTIN_FLOW_DIR / safe).is_dir():
        return False  # 内置流程不可删（同内置工作流规则）
    d = (FLOW_DIR / safe).resolve()
    if d.is_dir() and d.parent == FLOW_DIR.resolve():
        shutil.rmtree(d)
        return True
    return False


# ── 接线规划（compose_flow 与 build_form 共用，防两处漂移） ────────

def _typed_refs(template: dict) -> dict:
    """模板里"来自上游引用"的连线目标，按类型分类：{image|mask|latent: [{field,node}]}。"""
    by_type: dict[str, list] = {t: [] for t in _TYPES}
    for nid, node in template.items():
        for field, val in (node.get("inputs") or {}).items():
            if isinstance(val, list) and len(val) == 2 and isinstance(val[0], str):
                t = _field_type(field)
                if t:
                    by_type[t].append({"field": field, "node": nid})
    return by_type


def _field_type(field: str) -> str | None:
    if field in ("image", "pixels"):
        return "image"
    if field == "mask":
        return "mask"
    if field == "latent_image":
        return "latent"
    return None


def _plan(flow: dict) -> dict:
    """校验流程并计算接线方案（不改 api）。返回：
    steps(含 _mod)/wired{(step,type)->(src_step, targets)}/entry/required_nodes"""
    steps = flow.get("steps") or []
    if not steps:
        raise WfError("这条流程是空的（没有任何步骤）")
    ids = [s.get("id") for s in steps]
    for sid in ids:
        if not _valid_step_id(sid):
            raise WfError(f"步骤 id 只能是字母/数字/下划线，收到 {sid!r}")
    if len(set(ids)) != len(ids):
        raise WfError("步骤 id 重复")
    sid_set = set(ids)

    for s in steps:
        s["_mod"] = load_module(s["module"])

    # 输出 slot / 类型化输入目标
    out_slots: dict[str, dict] = {}
    typed_targets: dict[str, dict] = {}
    for s in steps:
        outs: dict[str, dict] = {}
        for o in (s["_mod"].get("outputs") or []):
            outs[o["type"]] = {"node": f"{s['id']}_{o['node']}", "slot": int(o.get("slot", 0))}
        out_slots[s["id"]] = outs
        typed_targets[s["id"]] = _typed_refs(s["_mod"]["template"])

    # 显式连线 + bind
    wired: dict[tuple[str, str], tuple[str, list]] = {}
    wires = list(flow.get("wires") or [])
    for s in steps:
        for b in (s.get("bind") or []):
            wires.append({"from": b.get("from"), "to": f"{s['id']}.{b.get('input')}"})
    for w in wires:
        src, dst = w.get("from") or "", w.get("to") or ""
        if "." not in dst or src not in sid_set:
            raise WfError(f"连线格式不对：{src} → {dst}（应为 步骤id → 步骤id.image/mask/latent）")
        dstep, dslot = dst.split(".", 1)
        if dstep not in sid_set:
            raise WfError(f"连线指向不存在的步骤：{dstep}")
        if dslot not in _TYPES:
            raise WfError(f"连线目标只能是 {'/'.join(_TYPES)}，收到 {dslot}")
        if not out_slots[src].get(dslot):
            label = next((x.get("label") or x["module"] for x in steps if x["id"] == src), src)
            raise WfError(f"「{label}」这一步没有 {dslot} 输出，连不到 {dstep}.{dslot}")
        targets = typed_targets[dstep][dslot]
        if not targets:
            label = next((x.get("label") or x["module"] for x in steps if x["id"] == dstep), dstep)
            raise WfError(f"「{label}」这一步没有可接收 {dslot} 的输入，连线无效")
        wired[(dstep, dslot)] = (src, targets)

    # 自动缝线：步骤的该类型输入在模板里本来就连着自己的加载器，且未被显式接线/bind
    # → 改接"最近的上游同类型输出"。没有上游的同类型输出（典型=首步的原图加载器）
    #   自然保持未接线，由下面的 entry 认定。
    for i, s in enumerate(steps):
        for ttype, targets in typed_targets[s["id"]].items():
            if (s["id"], ttype) in wired or not targets:
                continue
            src_id = None
            for prev in reversed(steps[:i]):
                if out_slots[prev["id"]].get(ttype):
                    src_id = prev["id"]
                    break
            if src_id is None:
                continue
            wired[(s["id"], ttype)] = (src_id, targets)

    # 流程入口：第一个未被喂图的 image 输入（其加载器参数即面板上的"原图"）
    entry = None
    for s in steps:
        for inp in (s["_mod"].get("inputs") or []):
            if inp["type"] == "image" and (s["id"], "image") not in wired:
                entry = {"kind": "image", "step": s["id"]}
                break
        if entry:
            break

    required = sorted({n["class_type"] for s in steps for n in s["_mod"]["template"].values()})
    return {"steps": steps, "out_slots": out_slots, "wired": wired,
            "entry": entry, "required_nodes": required}


# ── 缝接成完整 API prompt ─────────────────────────────────────────

def compose_flow(flow: dict, values: dict, warnings: list) -> tuple[dict, dict]:
    """把流程缝成完整 API prompt + 实例级 meta（供 inject_params/submit 复用）。

    values: {"image": 入口图, "s1": {"param": ...}, "s2": {...}}
    """
    plan = _plan(flow)
    steps, wired, out_slots = plan["steps"], plan["wired"], plan["out_slots"]

    # 1) 合并：节点命名空间化，模板内部连线同步改名
    api: dict = {}
    for s in steps:
        renamed = {nid: f"{s['id']}_{nid}" for nid in s["_mod"]["template"]}
        for nid, node in s["_mod"]["template"].items():
            api[renamed[nid]] = {"class_type": node["class_type"],
                                 "inputs": copy.deepcopy(node.get("inputs") or {})}
        for node in api.values():
            for field, val in node["inputs"].items():
                if isinstance(val, list) and len(val) == 2 and val[0] in renamed:
                    node["inputs"][field] = [renamed[val[0]], val[1]]

    # 2) 应用接线：下游每处该类型引用改指向来源输出
    for (dstep, dslot), (src_id, targets) in wired.items():
        src = out_slots[src_id][dslot]
        for t in targets:
            nid = f"{dstep}_{t['node']}"
            if nid in api:
                api[nid]["inputs"][t["field"]] = [src["node"], src["slot"]]

    # 3) 被接线喂图的加载器 → 孤立，剪掉
    orphaned = {f"{s['id']}_{inp['node']}" for s in steps
                for inp in (s["_mod"].get("inputs") or [])
                if (s["id"], inp["type"]) in wired}

    # 4) 可达性剪枝：从保存节点沿引用闭包保留（遇孤立加载器即止）
    def refs_of(node: dict) -> set:
        return {v[0] for v in (node.get("inputs") or {}).values()
                if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)}
    survivors: set = set()
    stack = [nid for nid, n in api.items() if n["class_type"] in ("SaveImage", "PreviewImage")]
    while stack:
        nid = stack.pop()
        if nid in survivors:
            continue
        if nid in orphaned:
            # 该加载器已被上游喂图取代；它自己的引用者（消费者）若还活着会另有路径到达
            continue
        survivors.add(nid)
        stack.extend(refs_of(api[nid]))
    # 消费者只引用孤立加载器时：加载器剪了，消费者的引用必须改指上游——wired 已改写过的
    # 节点引用的是 out_slots 里的源节点（非加载器），所以闭包能继续走通；此处 survivors
    # 里若有节点仍引用被剪掉的加载器（说明该处未被 wired 改写），属于模块 JSON 异常。
    dangling = [(nid, f, v) for nid, n in api.items() if nid in survivors
                for f, v in n["inputs"].items()
                if isinstance(v, list) and v[0] not in survivors]
    if dangling:
        nid, field, ref = dangling[0]
        raise WfError(f"缝接产物悬空引用：节点 {nid} 的 {field} 指向不存在的 {ref[0]}（模块 JSON 异常）")
    api = {nid: n for nid, n in api.items() if nid in survivors}

    # 5) 实例级 meta：params 命名空间化，被占用/被剪的参数隐藏
    meta_params: list = []
    for s in steps:
        bound_keys = {b.get("input") for b in (s.get("bind") or [])}
        for p in (s["_mod"].get("params") or []):
            if p.get("type") in _TYPES and (s["id"], p["type"]) in wired:
                continue  # 该输入已由上游喂图
            if p.get("key") in bound_keys:
                continue
            q = dict(p)
            q["key"] = f"{s['id']}::{p['key']}"
            if "node" in q:
                q["node"] = f"{s['id']}_{q['node']}"
                if q["node"] not in api:
                    continue  # 节点被剪枝，参数一并隐藏
            if q.get("targets"):
                q["targets"] = [{**t, "node": f"{s['id']}_{t['node']}"}
                                for t in q["targets"] if f"{s['id']}_{t['node']}" in api]
                if not q["targets"]:
                    continue
            meta_params.append(q)
    meta = {
        "id": (flow.get("_flow") or {}).get("id", "flow"),
        "name": (flow.get("_flow") or {}).get("name", "组合流程"),
        "params": meta_params,
        # 产物 = 链上全部保存节点（中间步产物也入图库，方便取用）
        "outputs": [{"node": nid} for nid, n in api.items()
                    if n["class_type"] in ("SaveImage", "PreviewImage")],
        "max_wait": (flow.get("_flow") or {}).get("max_wait", 900),
    }
    return api, meta


def build_form(flow: dict) -> tuple[list, dict | None]:
    """给面板的表单声明：每步可调参数 + 流程入口。与 compose_flow 共用 _plan。"""
    plan = _plan(flow)
    wired = plan["wired"]
    form = []
    for s in plan["steps"]:
        mod = s["_mod"]
        bound_keys = {b.get("input") for b in (s.get("bind") or [])}
        params = []
        for p in mod.get("params") or []:
            if p.get("type") in _TYPES and (s["id"], p["type"]) in wired:
                continue
            if p.get("key") in bound_keys:
                continue
            params.append(dict(p))  # 保留 entry 标记：面板据此把入口图单独摆放
        form.append({"step": s["id"], "module": s["module"],
                     "label": s.get("label") or mod.get("name", s["module"]),
                     "desc": mod.get("desc", ""),
                     "inputs": mod.get("inputs") or [],
                     "outputs": mod.get("outputs") or [],
                     "params": params})
    return form, plan["entry"]


# ── 参数注入（复用 workflow_engine.inject_params，值展平成命名空间 key） ──

async def _inject_flow_params(api: dict, meta: dict, values: dict, warnings: list) -> dict:
    flat = {}
    img = values.get("image")
    for p in meta.get("params", []):
        inst, _, real_key = p["key"].partition("::")
        iv = values.get(inst) or {}
        if iv.get(real_key) not in (None, ""):
            flat[p["key"]] = iv[real_key]
        elif p.get("type") == "image" and p.get("entry") and img not in (None, ""):
            flat[p["key"]] = img
    return await we.inject_params("flow", meta, api, flat, warnings)


# ── 对外执行入口 ──────────────────────────────────────────────────

async def run_flow(flow_id: str, values: dict) -> str:
    loaded = _load_flow(flow_id)
    if not loaded:
        raise WfError(f"流程不存在：{flow_id}")
    meta_f, flow = loaded
    flow.setdefault("_flow", {})
    flow["_flow"].setdefault("id", flow_id)
    flow["_flow"].setdefault("name", meta_f.get("name", flow_id))
    flow["_flow"].setdefault("max_wait", meta_f.get("max_wait", 900))
    warnings: list = []
    api, meta = compose_flow(flow, values or {}, warnings)
    need = sorted({node["class_type"] for node in api.values()})
    info = await we._object_info(need)
    missing = [n for n in need if n not in info]
    if missing:
        raise WfError(f"当前 ComfyUI 缺少节点 {'、'.join(missing)}（自定义节点包没装或没重启？）")
    api = await _inject_flow_params(api, meta, values or {}, warnings)
    temp_inputs = api.pop("_cs_temp_inputs", [])
    return await we.submit_and_watch(api, meta, warnings, meta.get("name", flow_id), temp_inputs)


async def build_api(flow_id: str, values: dict) -> tuple[dict, dict]:
    """只构建不提交：缝接+注入参数，返回 (API 工作流, meta)。供「发送到 ComfyUI 打开」用。"""
    loaded = _load_flow(flow_id)
    if not loaded:
        raise WfError(f"流程不存在：{flow_id}")
    meta_f, flow = loaded
    flow.setdefault("_flow", {})
    flow["_flow"].setdefault("id", flow_id)
    flow["_flow"].setdefault("name", meta_f.get("name", flow_id))
    warnings: list = []
    api, meta = compose_flow(flow, values or {}, warnings)
    api = await _inject_flow_params(api, meta, values or {}, warnings)
    api.pop("_cs_temp_inputs", None)
    return api, meta
