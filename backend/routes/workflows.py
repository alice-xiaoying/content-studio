# -*- coding: utf-8 -*-
"""P6 生图工作台 · 工作流 API（P6-1）

GET  /api/workflows                 列表（meta + 能力状态）
GET  /api/workflows/{id}            单条详情（含参数声明）
POST /api/workflows/{id}/run        提交执行 → job_id
GET  /api/workflows/jobs/{job_id}   任务进度/结果
POST /api/workflows/import          导入 API 格式工作流 JSON
DELETE /api/workflows/{id}          删除（内置流不可删）
GET  /api/workflows/enums/{kind}    动态枚举（checkpoints/vae/...，供表单下拉）
"""
import json
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException

from services import workflow_engine as we
from services.workflow_engine import WfError

router = APIRouter(prefix="/api/workflows", tags=["生图工作流"])

_wd = Path(__file__).resolve().parent.parent / "workflows"


@router.get("")
async def list_wf():
    try:
        metas = we.list_workflows()
    except WfError as e:
        raise HTTPException(400, str(e))
    # 能力状态：一次拿全 required_nodes 做存在性检查（离线时全标 unavailable）
    need = sorted({n for m in metas for n in (m.get("required_nodes") or [])})
    have = set()
    comfy_ok = False
    if need:
        try:
            have = set(await we._object_info(need))
            comfy_ok = bool(have or need == [])
        except Exception:
            pass
    else:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=3) as _c:  # ssrf-ok: 固定本机 ComfyUI
                comfy_ok = (await _c.get(we._comfy_url() + "/system_stats")).status_code == 200
        except Exception:
            comfy_ok = False
    out = []
    for m in metas:
        miss = [n for n in (m.get("required_nodes") or []) if n not in have]
        out.append({**m,
                    "available": not miss,
                    "missing_nodes": miss,
                    "comfyui_running": comfy_ok})
    # 第 59 批 F4：把 ComfyUI 的真实基址一并返回。
    # 前端「在 ComfyUI 中打开」「发送到 ComfyUI 后跳转」原来写死 127.0.0.1:8188，
    # 端口一改（或走局域网）就打开一个空白页，而用户会以为"ComfyUI 挂了"。
    return {"workflows": out, "comfyui_running": comfy_ok, "comfyui_url": we._comfy_url()}


@router.get("/enums/{kind}")
async def get_enum(kind: str):
    if kind not in we._ENUM_NODE:
        raise HTTPException(404, f"未知枚举类型：{kind}")
    try:
        opts = await we.enum_options(kind)
    except Exception as e:
        raise HTTPException(400, f"读取模型列表失败（ComfyUI 是否在运行？）：{e}")
    return {"kind": kind, "options": opts}


@router.get("/jobs/{job_id}")
async def job_status(job_id: str):
    job = await we.get_job_async(job_id)
    if not job:
        raise HTTPException(404, "任务不存在（可能已被系统清理）")
    return {k: v for k, v in job.items() if k != "prompt_id"}


@router.get("/{wf_id}/form")
async def get_wf_form(wf_id: str):
    """统一表单声明（与 /api/flows/{id} 的 form 同构，前端一套组件两用）。"""
    loaded = we.load_workflow(wf_id)
    if not loaded:
        raise HTTPException(404, f"工作流不存在：{wf_id}")
    meta, _api = loaded
    return {"kind": "workflow", "id": wf_id, "meta": meta,
            "form": [{"step": "main", "module": None,
                      "label": meta.get("name", wf_id), "desc": meta.get("desc", ""),
                      "inputs": [], "outputs": [],
                      "params": meta.get("params") or []}]}


@router.get("/{wf_id}")
async def get_wf(wf_id: str):
    loaded = we.load_workflow(wf_id)
    if not loaded:
        raise HTTPException(404, f"工作流不存在：{wf_id}")
    meta, api = loaded
    return {"meta": meta, "workflow": api}


@router.post("/{wf_id}/run")
async def run_wf(wf_id: str, values: dict = Body(default={})):
    try:
        job_id = await we.run_workflow(wf_id, values)
        return {"job_id": job_id, "status": "running"}
    except WfError as e:
        raise HTTPException(400, str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"工作流执行异常：{e}")


@router.post("/{wf_id}/push_comfyui")
async def push_wf_to_comfyui(wf_id: str, values: dict = Body(default={})):
    """把当前参数值的工作流发送到 ComfyUI（写入 userdata/workflows/content_studio/），
    用户在 ComfyUI 侧边栏 Workflows → content_studio 里点开即得当前参数的节点图。"""
    try:
        api, meta = await we.build_api(wf_id, values)
        name = await we.push_to_comfyui(api, meta.get("name") or wf_id)
        return {"ok": True, "name": name, "comfyui_url": we._comfy_url()}
    except WfError as e:
        raise HTTPException(400, str(e))


@router.post("/import")
async def import_wf(data: dict = Body(...)):
    """body: {name, workflow: <API JSON 或 JSON 字符串>, category?}"""
    name = (data.get("name") or "").strip()
    raw = data.get("workflow")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raise HTTPException(400, "workflow 字段不是合法 JSON")
    if not name or not isinstance(raw, dict):
        raise HTTPException(400, "需要 name 和 workflow（API 格式 JSON）")
    try:
        wf_id = we.import_workflow(name, raw, data.get("category") or "我的")
        return {"id": wf_id, "ok": True}
    except WfError as e:
        raise HTTPException(400, str(e))


@router.delete("/{wf_id}")
async def delete_wf(wf_id: str):
    if we.delete_workflow(wf_id):
        return {"ok": True}
    raise HTTPException(400, "删除失败：内置工作流不可删除（可在 JSON 里改 name/category 隐藏），或该工作流不存在")
