# -*- coding: utf-8 -*-
"""P6 生图工作台 · 工作流引擎（P6-1）

职责：
- 工作流存储：data/workflows/<id>/{workflow.json, meta.json}
  （内置种子在 backend/workflows/，首次启动复制过去、之后只增不覆盖 ⇒ 升级不碰 data）
- 参数注入：深拷贝 workflow JSON，按 meta.params 声明把表单值写进 node/input
- 执行：POST /prompt → 后台轮询 /history → 产物经 /view 下载 → 自动进图库（Image 表）
- 能力预检：required_nodes / enum:checkpoints 空列表（外置盘未接）都给可读错误

设计约定（docs/v3.1-workbench-plan.md）：
- 云端生图不走这里（维持 generate_image_auto 的简单两件事）；本引擎=本地 ComfyUI 工作流化。
- 不动现有数据模型：图库零改动，工作流是纯新增文件域。
"""
import asyncio
import copy
import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path

import httpx

from config import DATA_DIR, UPLOAD_DIR, COMFYUI_DIR

COMFY_PORT = os.environ.get("COMFYUI_PORT", "8188")


def _comfy_url() -> str:
    """每次读环境变量，隔离探针可指到假服务器。"""
    return os.environ.get("COMFYUI_URL", f"http://127.0.0.1:{COMFY_PORT}")


# 内置种子目录（随代码走，升级会更新）
_BUILTIN_DIR = Path(__file__).resolve().parent.parent / "workflows"
# 用户工作流目录（data 域，升级永不触碰）
WF_DIR = Path(DATA_DIR) / "workflows"

# enum:X 参数 → (取列表用的节点, 字段)
_ENUM_NODE = {
    "checkpoints": "CheckpointLoaderSimple",
    "diffusion_models": "UNETLoader",
    "vae": "VAELoader",
    "clip": "CLIPLoader",
    "loras": "LoraLoader",
    "upscale_models": "UpscaleModelLoader",
}

# ── object_info 缓存（60s） ──────────────────────────────────────
_oi_cache = {"ts": 0.0, "data": None}


def invalidate_object_info():
    _oi_cache["ts"] = 0.0
    _oi_cache["data"] = None


async def _object_info(node_names=None) -> dict:
    """带 60s TTL 缓存的 /object_info。缓存全量、按需取子集。"""
    now = time.time()
    if _oi_cache["data"] is None or now - _oi_cache["ts"] >= 60:
        _oi_cache["data"] = await _fetch_oi(None)
        _oi_cache["ts"] = time.time()
    full = _oi_cache["data"]
    if node_names is None:
        return full
    subset = {k: full[k] for k in node_names if k in full}
    if len(subset) == len(node_names):
        return subset
    # 全量缓存里缺的节点（可能是新增/缓存时 ComfyUI 没加载全）→ 定向再查一次
    extra = await _fetch_oi([n for n in node_names if n not in full])
    subset.update({k: v for k, v in extra.items() if k in node_names})
    return subset


async def _fetch_oi(node_names) -> dict:
    url = _comfy_url()
    path = "/object_info"
    if node_names:
        path = "/object_info/" + ",".join(node_names)
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(url + path)
        if r.status_code != 200:
            return {}
        return r.json() or {}


def _combo_options(input_defs: dict, key: str) -> list:
    """从节点 spec 提 combo 选项（兼容新旧两种形状，同 comfyui_client）。"""
    raw = input_defs.get(key)
    if not isinstance(raw, list) or not raw:
        return []
    first = raw[0]
    if isinstance(first, list):
        return [m for m in first if isinstance(m, str)]
    if isinstance(first, str) and first.upper() == "COMBO" and len(raw) > 1 and isinstance(raw[1], dict):
        opts = raw[1].get("options")
        return [m for m in opts if isinstance(m, str)] if isinstance(opts, list) else []
    if isinstance(first, str):
        return [m for m in raw if isinstance(m, str) and m.upper() != "COMBO"]
    return []


async def enum_options(enum_kind: str) -> list:
    """动态枚举列表：checkpoints / diffusion_models / vae / clip / loras / upscale_models。"""
    node = _ENUM_NODE.get(enum_kind)
    if not node:
        return []
    field = _ENUM_FIELD[enum_kind]   # 与 inject_params 共用一张表，避免两处各写一份漂移
    info = await _object_info([node])
    spec = info.get(node, {}).get("input", {}).get("required", {})
    return _combo_options(spec, field)


# ── 存储：种子复制 + 读取 ───────────────────────────────────────

_SEED_HASH_FILE = "seed_hash.txt"


def _seed_hash(d: Path) -> str:
    """目录内容指纹（workflow.json + meta.json）。"""
    import hashlib
    h = hashlib.md5()
    for name in ("workflow.json", "meta.json"):
        p = d / name
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()


def ensure_seeded():
    """首次启动把内置种子工作流复制进 data/workflows/。
    用户改过的不覆盖；用户没改但内置已更新的自动升级（解决 bnb-nf4→GGUF 类种子迭代）。"""
    WF_DIR.mkdir(parents=True, exist_ok=True)
    if not _BUILTIN_DIR.is_dir():
        return []
    copied = []
    upgraded = []
    for src in _BUILTIN_DIR.iterdir():
        if not (src.is_dir() and (src / "workflow.json").exists()):
            continue
        dst = WF_DIR / src.name
        src_hash = _seed_hash(src)
        if not (dst / "workflow.json").exists():
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / "workflow.json", dst / "workflow.json")
            if (src / "meta.json").exists():
                shutil.copy2(src / "meta.json", dst / "meta.json")
            (dst / _SEED_HASH_FILE).write_text(src_hash, encoding="utf-8")
            copied.append(src.name)
            continue
        # 已存在：用户改过 → 不动；内置更新且用户没改 → 自动升级
        recorded = ""
        hp = dst / _SEED_HASH_FILE
        if hp.exists():
            recorded = hp.read_text(encoding="utf-8").strip()
        if not recorded:
            # 存量安装（升级前的数据没有 hash 记录）：内容与内置一致 → 写记录并随内置升级；
            # 内容不同（用户改过或旧版种子）→ 认定为用户数据，写入当前内容哈希后不动。
            if _seed_hash(dst) == src_hash:
                hp.write_text(src_hash, encoding="utf-8")
            else:
                hp.write_text(_seed_hash(dst), encoding="utf-8")
                # 内容不同且无记录：大概率是旧版种子（如 bnb-nf4）而非用户手改。
                # 内置 meta.desc/name 与 data 完全一致 = 没改过界面文案 → 安全升级 workflow 本体。
                try:
                    src_meta = json.loads((src / "meta.json").read_text(encoding="utf-8")) if (src / "meta.json").exists() else {}
                    dst_meta = json.loads((dst / "meta.json").read_text(encoding="utf-8")) if (dst / "meta.json").exists() else {}
                    if src_meta and src_meta == dst_meta:
                        shutil.copy2(src / "workflow.json", dst / "workflow.json")
                        hp.write_text(src_hash, encoding="utf-8")
                        upgraded.append(src.name)
                except Exception:
                    pass
            continue
        if recorded != src_hash and _seed_hash(dst) == recorded:
            # 用户没改过（当前内容 == 上次种子记录），但内置种子变了 → 升级
            shutil.copy2(src / "workflow.json", dst / "workflow.json")
            if (src / "meta.json").exists():
                shutil.copy2(src / "meta.json", dst / "meta.json")
            hp.write_text(src_hash, encoding="utf-8")
            upgraded.append(src.name)
    if upgraded:
        print(f"[workflow] 内置种子已升级（用户未改）: {upgraded}")
    return copied


def _load_meta(wf_dir: Path) -> dict | None:
    mp = wf_dir / "meta.json"
    if not mp.exists():
        return None
    try:
        return json.loads(mp.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[workflow] meta 解析失败 {mp}: {e}")
        return None


def list_workflows() -> list[dict]:
    ensure_seeded()
    out = []
    for d in sorted(WF_DIR.iterdir()):
        if not (d.is_dir() and (d / "workflow.json").exists()):
            continue
        meta = _load_meta(d)
        if not meta:
            continue
        meta = dict(meta)
        meta["id"] = d.name
        meta["builtin"] = (_BUILTIN_DIR / d.name).is_dir()
        meta["custom"] = not meta["builtin"]
        out.append(meta)
    # meta.order 小的排前面（主力工作流置顶）；没有 order 的按目录名排在后面
    out.sort(key=lambda m: (m.get("order") if isinstance(m.get("order"), int) else 50, m["id"]))
    return out


def load_workflow(wf_id: str) -> tuple[dict, dict] | None:
    """返回 (meta, workflow_api_json)。wf_id 需通过目录名消毒。"""
    ensure_seeded()
    safe = re.sub(r"[^\w\-\.]", "", wf_id)
    d = (WF_DIR / safe).resolve()
    if not safe or safe in (".", "..") or d.parent != WF_DIR.resolve():
        return None
    if not (d.is_dir() and (d / "workflow.json").exists()):
        return None
    meta = _load_meta(d)
    try:
        wf = json.loads((d / "workflow.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    wf = {k: v for k, v in wf.items() if isinstance(v, dict)}  # 丢 _note 之类的说明行
    return meta or {"id": safe}, wf


def save_workflow(wf_id: str, meta: dict, workflow: dict):
    WF_DIR.mkdir(parents=True, exist_ok=True)
    d = WF_DIR / wf_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "workflow.json").write_text(
        json.dumps(workflow, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def delete_workflow(wf_id: str) -> bool:
    safe = re.sub(r"[^\w\-\.]", "", wf_id)
    if not safe or safe in (".", ".."):
        return False
    if (_BUILTIN_DIR / safe).is_dir():
        return False  # 内置流不允许删（可隐藏：改 meta）
    d = (WF_DIR / safe).resolve()
    if d.is_dir() and d.parent == WF_DIR.resolve():
        shutil.rmtree(d)
        return True
    return False


# ── 参数注入 ─────────────────────────────────────────────────────

class WfError(Exception):
    """人类可读的工作流错误（预检失败/参数缺失/注入越界）。"""


def _set_path(api: dict, node: str, field: str, value):
    n = api.get(str(node))
    if not isinstance(n, dict):
        raise WfError(f"注入失败：工作流里没有节点 {node}（工作流 JSON 与 meta 不匹配）")
    inputs = n.setdefault("inputs", {})
    # 旧写法是 `field not in inputs and field not in _node_widget_fields(api, node)`，
    # 而那个 helper 返回的就是 inputs.keys() —— 恒等于 `field not in inputs`（半个死条件）。
    # API 格式里所有 widget 值本来都在 inputs 里，所以这里只需判一处。
    if field not in inputs:
        raise WfError(f"注入失败：节点 {node}({n.get('class_type')}) 没有输入字段 {field}")
    inputs[field] = value


def _resolve_upload(value: str) -> str | Path:
    """参数里的图片引用。
    - 已是 ComfyUI input/ 里的文件名（如节气链的 jieqi_bg.png）→ 原样透传，不复制；
    - /uploads/xxx、uploads/xxx、绝对路径 → 返回本地路径（调用方复制进 input）。"""
    v = str(value).strip()
    # 纯文件名且已在 ComfyUI input 目录 → 透传
    if "/" not in v and "\\" not in v:
        try:
            if v and (_comfy_input_dir() / v).exists():
                return v
        except WfError:
            pass
    if v.startswith("/uploads/"):
        v = v[len("/uploads/"):]
    if v.startswith("uploads/"):
        v = v[len("uploads/"):]
    p = Path(v)
    if not p.is_absolute():
        p = Path(UPLOAD_DIR) / p
    if not p.exists():
        raise WfError(f"引用的图片不存在：{value}（可能已被删除）")
    return p


async def inject_params(wf_id: str, meta: dict, api: dict, values: dict, warnings: list | None = None) -> dict:
    """按 meta.params 把表单值写进 API 工作流。返回注入后的深拷贝。"""
    out = copy.deepcopy(api)
    warnings = warnings if warnings is not None else []
    for p in meta.get("params", []):
        key = p["key"]
        ptype = p.get("type", "string")
        val = values.get(key, p.get("default"))
        if ptype == "seed":
            if val in (None, "", "random"):
                _set_path(out, p["node"], p.get("input", "seed"), uuid.uuid4().int & (2**32 - 1))
            else:
                try:
                    seed_val = int(val)
                except (TypeError, ValueError):
                    # 旧代码直接 int(val)：表单里填了非数字 → 未捕获 ValueError → 500 堆栈
                    raise WfError(f"「{p.get('label', key)}」需要整数种子，收到 {val!r}")
                _set_path(out, p["node"], p.get("input", "seed"), seed_val)
            continue
        if val in (None, ""):
            if p.get("required"):
                raise WfError(f"参数「{p.get('label', key)}」是必填的")
            continue  # 可选项没填 → 保留工作流里的出厂默认值
        if ptype == "size":
            m = re.match(r"^(\d+)\s*[xX*×]\s*(\d+)$", str(val).strip())
            if not m:
                raise WfError(f"尺寸格式不对：{val}（应形如 1024x1024）")
            w, h = int(m.group(1)), int(m.group(2))
            targets = p.get("targets") or ([{"node": p["node"]}] if p.get("node") else [])
            if not targets:
                raise WfError(f"尺寸参数「{key}」既没有 node 也没有 targets，meta 配置错误")
            for t in targets:
                _set_path(out, t["node"], t.get("width", "width"), w)
                _set_path(out, t["node"], t.get("height", "height"), h)
            continue
        if ptype in ("image", "mask"):
            src = _resolve_upload(val)
            if isinstance(src, str):
                _set_path(out, p["node"], p.get("input", "image"), src)
                continue
            ext = src.suffix.lower() or ".png"
            name = f"wf_{wf_id}_{uuid.uuid4().hex[:8]}{ext}"
            input_dir = _comfy_input_dir()
            input_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, input_dir / name)
            out["_cs_temp_inputs"] = out.get("_cs_temp_inputs", []) + [name]
            _set_path(out, p["node"], p.get("input", "image"), name)
            continue
        if ptype.startswith("enum:"):
            kind = ptype.split(":", 1)[1]
            opts = await enum_options(kind)
            if not opts:
                raise WfError(
                    f"模型列表是空的（{kind}）。若模型放在外置硬盘上，请确认硬盘已接入，"
                    f"然后重启 ComfyUI 刷新模型列表。")
            if str(val) not in opts:
                if kind == "checkpoints":
                    fb = await _fallback_checkpoint(str(val), opts)
                    if fb != str(val):
                        warnings.append(f"底模「{val}」本机没有，已改用「{fb}」")
                    val = fb
                else:
                    raise WfError(f"「{p.get('label', key)}」选的值 `{val}` 不在可用列表里，"
                                  f"可选：{', '.join(opts[:10])}")
            _set_path(out, p["node"], p.get("input", _ENUM_FIELD[kind]), str(val))
            continue
        if ptype in ("int", "float"):
            # 同上：非数字输入要给可读错误，不能把 ValueError 漏成 500
            try:
                val = int(val) if ptype == "int" else float(val)
            except (TypeError, ValueError):
                raise WfError(f"「{p.get('label', key)}」需要{'整数' if ptype == 'int' else '数字'}，收到 {val!r}")
        elif ptype == "bool":
            val = str(val).lower() in ("true", "1", "yes", "on")
        elif ptype == "enum":
            opts = p.get("options", [])
            if opts and str(val) not in [str(o) for o in opts]:
                raise WfError(f"「{p.get('label', key)}」的值 `{val}` 不在选项里")
        _set_path(out, p["node"], p.get("input", "value"), val)
    return out


_ENUM_FIELD = {"checkpoints": "ckpt_name", "diffusion_models": "unet_name", "vae": "vae_name",
               "clip": "clip_name", "loras": "lora_name", "upscale_models": "model_name"}


async def _fallback_checkpoint(want: str, opts: list) -> str:
    """checkpoint 缺失时的兜底：优先社区微调模型（解剖结构远好于官方 base），
    want 在列表里则原样返回。sd_xl_base 只作最后备选——用户反馈过它出图扭曲（2026-10-24）。"""
    if want in opts:
        return want
    try:
        from routes.settings import _load as _sl
        saved = (_sl().get("comfyui_default_checkpoint") or "").strip()
        if saved in opts:
            return saved
    except Exception:
        pass
    for kw in ("animagine", "illustrious", "pony", "anything", "sd_xl", "sdxl", "v1-5"):
        for o in opts:
            if kw in o.lower():
                return o
    for o in opts:
        if "hunyuan" not in o.lower() and "3d" not in o.lower():
            return o
    return opts[0]


def _comfy_input_dir() -> Path:
    if COMFYUI_DIR is None:
        raise WfError("ComfyUI 未安装（找不到 ComfyUI 目录），无法执行本地工作流。")
    return COMFYUI_DIR / "input"


# ── 预检 ─────────────────────────────────────────────────────────

async def precheck(meta: dict, api: dict) -> None:
    """required_nodes 缺失 → 可读错误。运行前调用。"""
    need = meta.get("required_nodes") or []
    if not need:
        return
    info = await _object_info(need)
    missing = [n for n in need if n not in info]
    if missing:
        raise WfError(
            f"这条工作流需要节点 {'、'.join(missing)}，当前 ComfyUI 里没有。"
            f"通常是缺少对应自定义节点包（重启 ComfyUI 也加载不到时，需安装节点包）。")


# ── 执行与任务表 ─────────────────────────────────────────────────

_JOBS: dict[str, dict] = {}  # job_id -> {status, workflow, images, error, started, finished}
_JOB_PROMPT_MAP: dict[str, str] = {}  # job_id -> prompt_id（持久化，供重启后回退查 ComfyUI history）


def _job_map_path() -> Path:
    return Path(DATA_DIR) / "job_prompt_map.json"


def _load_job_map():
    p = _job_map_path()
    if p.exists():
        try:
            _JOB_PROMPT_MAP.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass


def _save_job_map():
    p = _job_map_path()
    try:
        # 只保留最近 50 条，避免文件无限膨胀
        items = list(_JOB_PROMPT_MAP.items())[-50:]
        p.write_text(json.dumps(dict(items), ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _prune_jobs():
    if len(_JOBS) <= 80:
        return
    done = sorted((j for j in _JOBS.values() if j["status"] in ("done", "error")),
                  key=lambda j: j.get("finished") or 0)
    for j in done[:len(_JOBS) - 80]:
        _JOBS.pop(j["job_id"], None)


def get_job(job_id: str) -> dict | None:
    """同步取任务（仅内存）。异步场景请用 get_job_async。"""
    return _JOBS.get(job_id)


async def get_job_async(job_id: str) -> dict | None:
    """取任务：先内存，miss 则从 ComfyUI history 恢复（跨重启可用）。"""
    if job_id in _JOBS:
        return _JOBS[job_id]
    return await _job_from_comfy_history(job_id)


async def _job_from_comfy_history(job_id: str) -> dict | None:
    """从 ComfyUI /history/{prompt_id} 恢复任务状态（后端重启后用）。"""
    if not _JOB_PROMPT_MAP:
        _load_job_map()
    prompt_id = _JOB_PROMPT_MAP.get(job_id)
    if not prompt_id:
        return None
    try:
        hist = await _fetch_history_sync(prompt_id)
    except Exception:
        return {"job_id": job_id, "status": "running", "workflow": "", "workflow_name": "",
                "images": [], "error": "", "warnings": [], "started": None, "finished": None}
    if not hist or prompt_id not in hist:
        return {"job_id": job_id, "status": "running", "workflow": "", "workflow_name": "",
                "images": [], "error": "", "warnings": [], "started": None, "finished": None}
    rec = hist[prompt_id] or {}
    st = rec.get("status") or {}
    if st.get("status_str") == "error":
        msg = ""
        for m in (st.get("messages") or []):
            if isinstance(m, list) and m and m[0] == "execution_error" and len(m) > 1:
                e = m[1] or {}
                msg = (f"节点 {e.get('node_id')}（{e.get('node_type')}）报错："
                       f"{e.get('exception_message', '')}")
                break
        return {"job_id": job_id, "status": "error", "workflow": "", "workflow_name": "",
                "images": [], "error": msg or "ComfyUI 执行出错", "warnings": [],
                "started": None, "finished": None}
    files = [img for o in (rec.get("outputs") or {}).values() for img in o.get("images", [])]
    if not files:
        return {"job_id": job_id, "status": "running", "workflow": "", "workflow_name": "",
                "images": [], "error": "", "warnings": [], "started": None, "finished": None}
    # 有产物：写入内存 job（不重复入库，_collect_images 在 _watch_job 里已跑过）
    job = _JOBS.get(job_id)
    if job and job.get("images"):
        return job
    images = await _collect_images(files)
    result = {"job_id": job_id, "status": "done" if images else "running",
              "workflow": "", "workflow_name": "",
              "images": images, "error": "", "warnings": [],
              "started": None, "finished": None}
    _JOBS[job_id] = result
    return result


async def _fetch_history_sync(prompt_id: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{_comfy_url()}/history/{prompt_id}")
        return r.json() if r.status_code == 200 else {}


async def _explain_reject(resp) -> str:
    try:
        body = resp.json()
        errs = body.get("node_errors") or {}
        parts = []
        for nid, ne in errs.items():
            for e in (ne.get("errors") or []):
                msg = e.get("detail") or e.get("message") or ""
                if msg:
                    parts.append(f"节点{nid}: {msg}")
        if not parts:
            err = body.get("error") or {}
            msg = err.get("message") or str(body)
            parts.append(msg)
        return "; ".join(str(x)[:120] for x in parts[:3])
    except Exception:
        return (resp.text or "")[:200]


async def run_workflow(wf_id: str, values: dict) -> str:
    """提交工作流，返回 job_id；后台任务轮询历史并把产物落图库。"""
    loaded = load_workflow(wf_id)
    if not loaded:
        raise WfError(f"工作流不存在：{wf_id}")
    meta, api = loaded
    await precheck(meta, api)
    warnings: list = []
    injected = await inject_params(meta.get("id", wf_id), meta, api, values or {}, warnings)
    temp_inputs = injected.pop("_cs_temp_inputs", [])
    return await submit_and_watch(injected, meta, warnings, wf_id, temp_inputs)


async def build_api(wf_id: str, values: dict) -> tuple[dict, dict]:
    """只构建不提交：加载+注入参数，返回 (API 工作流, meta)。
    供「发送到 ComfyUI 打开」用——产物写进 ComfyUI userdata/workflows/，
    用户在 ComfyUI 侧边栏 Workflows 里点开即得到当前参数值的图。"""
    loaded = load_workflow(wf_id)
    if not loaded:
        raise WfError(f"工作流不存在：{wf_id}")
    meta, api = loaded
    warnings: list = []
    injected = await inject_params(meta.get("id", wf_id), meta, api, values or {}, warnings)
    injected.pop("_cs_temp_inputs", None)  # 上传的临时图已在 ComfyUI input/ 里，引用保留
    return injected, meta


async def push_to_comfyui(api: dict, name: str) -> str:
    """把 API 工作流写进 ComfyUI 的 userdata/workflows/content_studio/<name>.json（覆盖同名）。
    ComfyUI 前端侧边栏 Workflows → content_studio 文件夹里即可看到并打开
    （前端 1.53 会自动识别 API 格式）。返回写入后的工作流名。
    文件名做安全消毒（userdata 路径不允许 :\\/*?\"<>| ；`#` 会被当 URL 片段、`%` 会被当转义，
    两者都会让 URL 指到别处，所以一起换掉）。"""
    safe = re.sub(r'[:\\/*?"<>|\s#%]+', "_", str(name)).strip("_") or "workflow"
    fname = f"workflows/content_studio/{safe}.json"
    quoted = "workflows%2Fcontent_studio%2F" + safe + ".json"
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            r = await client.post(f"{_comfy_url()}/userdata/{quoted}?overwrite=true",
                                  content=json.dumps(api, ensure_ascii=False).encode("utf-8"),
                                  headers={"Content-Type": "application/json"})
        except Exception as e:
            raise WfError(f"连不上 ComfyUI（{e}）。请先启动 ComfyUI 再发送。")
    if r.status_code not in (200, 201):
        raise WfError(f"写入 ComfyUI 失败（HTTP {r.status_code}）：{r.text[:200]}")
    return fname


async def submit_and_watch(injected: dict, meta: dict, warnings: list,
                           wf_label: str, temp_inputs: list) -> str:
    """把注入完成的 API 提交给 ComfyUI 并挂后台监视（工作流与组合流程共用）。"""
    payload = {"prompt": injected, "client_id": "content-studio-workflow"}
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(_comfy_url() + "/prompt", json=payload)
        if r.status_code != 200:
            for t in temp_inputs:
                try:
                    (_comfy_input_dir() / t).unlink(missing_ok=True)
                except Exception:
                    pass
            raise WfError(f"ComfyUI 拒单（HTTP {r.status_code}）：{await _explain_reject(r)}")
        prompt_id = r.json()["prompt_id"]

    job_id = uuid.uuid4().hex
    _JOBS[job_id] = {"job_id": job_id, "status": "running", "workflow": wf_label,
                     "workflow_name": meta.get("name", wf_label),
                     "prompt_id": prompt_id, "images": [], "error": "",
                     "warnings": warnings,
                     "started": time.time(), "finished": None}
    _JOB_PROMPT_MAP[job_id] = prompt_id
    _save_job_map()
    _prune_jobs()
    asyncio.create_task(_watch_job(job_id, prompt_id, meta, temp_inputs))
    return job_id


async def _watch_job(job_id, prompt_id, meta, temp_inputs):
    job = _JOBS[job_id]
    max_wait = int(meta.get("max_wait", 600))
    deadline = time.time() + max_wait
    try:
        while time.time() < deadline:
            await asyncio.sleep(2)
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    r = await client.get(f"{_comfy_url()}/history/{prompt_id}")
            except Exception:
                continue
            if r.status_code != 200:
                continue
            hist = r.json()
            if prompt_id not in hist:
                continue
            rec = hist[prompt_id] or {}
            st = rec.get("status") or {}
            if st.get("status_str") == "error":
                msg = ""
                for m in (st.get("messages") or []):
                    if isinstance(m, list) and m and m[0] == "execution_error" and len(m) > 1:
                        e = m[1] or {}
                        msg = (f"节点 {e.get('node_id')}（{e.get('node_type')}）报错："
                               f"{e.get('exception_message', '')}")
                        break
                job["status"] = "error"
                job["error"] = msg or "ComfyUI 执行出错（见 ComfyUI 日志）"
                job["finished"] = time.time()
                return
            outputs = rec.get("outputs", {})
            want_nodes = {str(o.get("node")) for o in meta.get("outputs", [])} or None
            files = []
            for nid, o in outputs.items():
                if want_nodes and nid not in want_nodes:
                    continue
                for img in o.get("images", []):
                    files.append(img)
            if not files:
                continue
            job["images"] = await _collect_images(files)
            job["status"] = "done"
            job["finished"] = time.time()
            return
        job["status"] = "error"
        job["error"] = f"等待超时（{max_wait}s）。工作流可能仍在 ComfyUI 里运行，可稍后在图库查看。"
        job["finished"] = time.time()
    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
        job["finished"] = time.time()
    finally:
        for t in temp_inputs:
            try:
                (_comfy_input_dir() / t).unlink(missing_ok=True)
            except Exception:
                pass


async def _collect_images(files: list[dict]) -> list[dict]:
    """从 ComfyUI 取产物（/view），写入图库（Image 表，source=workflow）。
    生成产物不受 20MB 上传限制约束（4x 放长大图很常见），直接落盘。"""
    from database import SessionLocal
    from models import Image as ImageModel
    from PIL import Image as PILImage
    upload_dir = Path(UPLOAD_DIR)
    upload_dir.mkdir(exist_ok=True)
    out = []
    async with httpx.AsyncClient(timeout=120) as client:
        for f in files:
            sub = f.get("subfolder", "")
            params = {"filename": f["filename"], "subfolder": sub, "type": f.get("type", "output")}
            r = await client.get(_comfy_url() + "/view", params=params)
            if r.status_code != 200:
                continue
            orig = f["filename"]
            ext = orig.rsplit(".", 1)[-1].lower() if "." in orig else "png"
            filename = f"{uuid.uuid4().hex}.{ext}"
            (upload_dir / filename).write_bytes(r.content)
            try:
                with PILImage.open(upload_dir / filename) as im:
                    width, height = im.size
            except Exception:
                width = height = 0
            db = SessionLocal()
            try:
                img = ImageModel(
                    filename=filename, original_name=orig,
                    filepath=f"uploads/{filename}", width=width, height=height,
                    file_size=len(r.content), mime_type=f"image/{ext if ext != 'jpg' else 'jpeg'}",
                    source="workflow",
                )
                db.add(img)
                db.commit()
                db.refresh(img)
                out.append({"image_id": img.id, "url": f"/uploads/{filename}",
                            "width": width, "height": height})
            finally:
                db.close()
    return out


# ── 导入用户工作流（UI/裸 API 都收） ────────────────────────────

def import_workflow(name: str, raw: dict, category: str = "我的") -> str:
    """接受完整 UI 格式或 API 格式 JSON；API 格式自动抽参数。返回 wf_id。"""
    if "nodes" in raw and "links" in raw:
        raise WfError("暂不支持 UI（连线画布）格式导入。请在 ComfyUI 里用「工作流→导出 API」"
                      "另存 API 版 JSON 再导入。")
    if not all(isinstance(v, dict) and v.get("class_type") for k, v in raw.items()):
        raise WfError("看起来不是有效的 ComfyUI API 工作流 JSON。")
    wf_id = re.sub(r"[^\w\-]", "_", name)[:40] or "myflow"
    base, i = wf_id, 2
    while (WF_DIR / wf_id).exists():
        wf_id = f"{base}_{i}"
        i += 1
    params = _auto_params(raw)
    meta = {"id": wf_id, "name": name, "category": category, "desc": "用户导入",
            "params": params, "outputs": _auto_outputs(raw)}
    save_workflow(wf_id, meta, raw)
    return wf_id


def _auto_params(api: dict) -> list:
    """从 API 工作流自动抽常见可调参数（CLIPTextEncode.text / KSampler / 尺寸 / 模型）。"""
    params = []
    seen_pos = 0
    for nid, node in api.items():
        ct = node.get("class_type")
        ins = node.get("inputs", {})
        if ct == "CLIPTextEncode" and isinstance(ins.get("text"), str):
            seen_pos += 1
            params.append({"key": f"prompt{nid}", "label": ("正向提示词" if seen_pos == 1 else "负向提示词" if seen_pos == 2 else f"文本{nid}"),
                           "type": "textarea", "node": nid, "input": "text",
                           "default": ins.get("text"), "required": seen_pos == 1})
        elif ct == "KSampler":
            params.append({"key": f"seed{nid}", "label": "种子", "type": "seed", "node": nid, "input": "seed"})
            if isinstance(ins.get("steps"), int):
                params.append({"key": f"steps{nid}", "label": "步数", "type": "int", "node": nid,
                               "input": "steps", "default": ins["steps"], "min": 1, "max": 120})
        elif ct in ("EmptyLatentImage", "EmptySD3LatentImage", "EmptyFlux2LatentImage"):
            params.append({"key": f"size{nid}", "label": "尺寸", "type": "size", "node": nid,
                           "default": f"{ins.get('width', 1024)}x{ins.get('height', 1024)}"})
        elif ct == "CheckpointLoaderSimple":
            params.append({"key": f"ckpt{nid}", "label": "底模", "type": "enum:checkpoints",
                           "node": nid, "input": "ckpt_name", "default": ins.get("ckpt_name")})
        elif ct == "LoadImage":
            params.append({"key": f"img{nid}", "label": "输入图片", "type": "image", "node": nid, "input": "image"})
    return params


def _auto_outputs(api: dict) -> list:
    return [{"node": nid} for nid, node in api.items()
            if node.get("class_type") in ("SaveImage", "PreviewImage")]
