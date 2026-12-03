# -*- coding: utf-8 -*-
"""P6 生图工作台 · 组合流程 API（P6-4 可组合壳）

GET  /api/flows                  流程列表（步骤名/可用性）
GET  /api/flows/modules          模块库（选择器用）
GET  /api/flows/{id}             详情（flow.json + 实例级参数表单声明 form）
POST /api/flows/{id}/run         提交执行 → job_id（body: {"image":..., "s1":{...}, ...}）
POST /api/flows                  新建/保存流程 {id?, name, flow}
DELETE /api/flows/{id}           删除（内置不可删）
任务状态复用 /api/workflows/jobs/{job_id}。
"""
import json
import re

from fastapi import APIRouter, Body, HTTPException

from services import flow_engine as fe
from services import workflow_engine as we
from services.workflow_engine import WfError

router = APIRouter(prefix="/api/flows", tags=["生图组合流程"])


@router.get("")
async def list_flows():
    try:
        flows = fe.list_flows()
    except WfError as e:
        raise HTTPException(400, str(e))
    need = sorted({n for f in flows for n in (f.get("required_nodes") or [])})
    have = set()
    comfy_ok = False
    if need:
        try:
            have = set(await we._object_info(need))
            comfy_ok = True
        except Exception:
            pass
    else:
        try:
            import httpx
            comfy_ok = (await httpx.AsyncClient(timeout=3).get(we._comfy_url() + "/system_stats")).status_code == 200  # ssrf-ok: 固定本机 ComfyUI
        except Exception:
            comfy_ok = False
    out = []
    for f in flows:
        miss = [n for n in (f.get("required_nodes") or []) if n not in have]
        out.append({**f, "available": not miss, "missing_nodes": miss,
                    "comfyui_running": comfy_ok})
    return {"flows": out, "comfyui_running": comfy_ok, "comfyui_url": we._comfy_url()}


@router.get("/modules")
async def list_mods():
    try:
        mods = fe.list_modules()
    except WfError as e:
        raise HTTPException(400, str(e))
    need = sorted({n for m in mods for n in (m.get("required_nodes") or [])})
    have = set()
    try:
        have = set(await we._object_info(need))
    except Exception:
        pass
    for m in mods:
        miss = [n for n in (m.get("required_nodes") or []) if n not in have]
        m["available"] = not miss
        m["missing_nodes"] = miss
        m.pop("template", None)  # 选择器不需要节点细节
    return {"modules": mods}


@router.get("/{flow_id}")
async def get_flow(flow_id: str):
    loaded = fe._load_flow(flow_id)
    if not loaded:
        raise HTTPException(404, f"流程不存在：{flow_id}")
    meta, flow = loaded
    try:
        form, entry = fe.build_form(flow)
    except WfError as e:
        raise HTTPException(400, str(e))
    return {"meta": meta, "flow": {k: v for k, v in flow.items() if k != "_mod"} |
            {"steps": [{k: v for k, v in s.items() if k != "_mod"} for s in flow.get("steps") or []]},
            "form": form, "entry": entry}


@router.post("/{flow_id}/run")
async def run_flow(flow_id: str, values: dict = Body(default={})):
    try:
        job_id = await fe.run_flow(flow_id, values)
        return {"job_id": job_id, "status": "running"}
    except WfError as e:
        raise HTTPException(400, str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"流程执行异常：{e}")


@router.post("/{flow_id}/push_comfyui")
async def push_flow_to_comfyui(flow_id: str, values: dict = Body(default={})):
    """把当前参数值的组合流程缝接后发送到 ComfyUI（写入 userdata/workflows/content_studio/）。"""
    try:
        api, meta = await fe.build_api(flow_id, values)
        name = await we.push_to_comfyui(api, meta.get("name") or flow_id)
        return {"ok": True, "name": name, "comfyui_url": we._comfy_url()}
    except WfError as e:
        raise HTTPException(400, str(e))


@router.post("")
async def save_flow(data: dict = Body(...)):
    """body: {name, flow: {steps, wires, _flow?}, id?}——面板"保存为流程"。"""
    name = (data.get("name") or "").strip()
    flow = data.get("flow")
    if not name or not isinstance(flow, dict) or not flow.get("steps"):
        raise HTTPException(400, "需要 name 和 flow（含 steps）")
    fid = data.get("id") or re.sub(r"[^\w]", "_", name)[:40] or "myflow"
    fid = re.sub(r"[^\w\-\.]", "", fid)
    if fid in (".", "..") or not fid:
        raise HTTPException(400, "流程 id 不合法")
    if (fe._BUILTIN_FLOW_DIR / fid).is_dir():
        fid = f"{fid}_custom"
    # 校验模块都存在、步骤 id 合法
    for s in flow.get("steps") or []:
        if not fe._valid_step_id(s.get("id")):
            raise HTTPException(400, f"步骤 id 只能是字母/数字/下划线：{s.get('id')!r}")
        try:
            fe.load_module(s["module"])
        except WfError as e:
            raise HTTPException(400, str(e))
    flow.setdefault("_flow", {})
    flow["_flow"]["id"] = fid
    flow["_flow"]["name"] = name
    flow["_flow"].setdefault("max_wait", 900)
    fe.save_flow(fid, {"name": name, "category": "我的", "desc": data.get("desc") or ""}, flow)
    return {"id": fid, "ok": True}


@router.delete("/{flow_id}")
async def delete_flow(flow_id: str):
    if fe.delete_flow(flow_id):
        return {"ok": True}
    raise HTTPException(400, "删除失败：内置流程不可删除，或该流程不存在")
