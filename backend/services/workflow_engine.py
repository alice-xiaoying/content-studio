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
    field = {"checkpoints": "ckpt_name", "diffusion_models": "unet_name", "vae": "vae_name",
             "clip": "clip_name", "loras": "lora_name", "upscale_models": "model_name"}[enum_kind]
    info = await _object_info([node])
    spec = info.get(node, {}).get("input", {}).get("required", {})
    return _combo_options(spec, field)


# ── 存储：种子复制 + 读取 ───────────────────────────────────────

def ensure_seeded():
    """首次启动把内置种子工作流复制进 data/workflows/；已存在的不覆盖（用户可能改过）。"""
    WF_DIR.mkdir(parents=True, exist_ok=True)
    if not _BUILTIN_DIR.is_dir():
        return []
    copied = []
    for src in _BUILTIN_DIR.iterdir():
        if not (src.is_dir() and (src / "workflow.json").exists()):
            continue
        dst = WF_DIR / src.name
        if not (dst / "workflow.json").exists():
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / "workflow.json", dst / "workflow.json")
            if (src / "meta.json").exists():
                shutil.copy2(src / "meta.json", dst / "meta.json")
            copied.append(src.name)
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
    if field not in inputs and field not in _node_widget_fields(api, str(node)):
        # 允许写不存在的 widget 字段？不允许——拼错 meta 会静默无效，必须炸出来
        raise WfError(f"注入失败：节点 {node}({n.get('class_type')}) 没有输入字段 {field}")
    inputs[field] = value


def _node_widget_fields(api: dict, node: str) -> set:
    """节点的现有输入键集合（连线+值），用于校验注入字段存在。"""
    n = api.get(str(node)) or {}
    return set((n.get("inputs") or {}).keys())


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
            _set_path(out, p["node"], p.get("input", "seed"),
                      uuid.uuid4().int & (2**32 - 1) if val in (None, "", "random") else int(val))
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
        if ptype == "int":
            val = int(val)
        elif ptype == "float":
            val = float(val)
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
    """checkpoint 缺失时的兜底：优先 sd_xl，其次任何非 3D/视频模型。want 在列表里则原样返回。"""
    if want in opts:
        return want
    try:
        from routes.settings import _load as _sl
        saved = (_sl().get("comfyui_default_checkpoint") or "").strip()
        if saved in opts:
            return saved
    except Exception:
        pass
    for kw in ("sd_xl", "sdxl", "illustrious", "animagine", "anything", "v1-5"):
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


def _prune_jobs():
    if len(_JOBS) <= 80:
        return
    done = sorted((j for j in _JOBS.values() if j["status"] in ("done", "error")),
                  key=lambda j: j.get("finished") or 0)
    for j in done[:len(_JOBS) - 80]:
        _JOBS.pop(j["job_id"], None)


def get_job(job_id: str) -> dict | None:
    return _JOBS.get(job_id)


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
