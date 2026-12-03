# -*- coding: utf-8 -*-
"""模型路径管理路由（第28批 / 任务 #73）

设置页「本地ComfyUI」tab 的模型路径卡片后端：
  - 添加路径（映射 / 直放两种模式；散装目录自动识别归类 + 同卷硬链接镜像）
  - 弹原生目录选择器（tkinter，本项目是本地 Web 应用，前端拿不到真实路径）
  - 写 ComfyUI/extra_model_paths.yaml 托管块（块外用户内容不动）
  - 删除 / 重新识别 / 在文件管理器打开目标目录
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from services import model_paths as mp

router = APIRouter(prefix="/api/model_paths", tags=["模型路径管理"])


def _wrap(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except mp.MpError as e:
        raise HTTPException(status_code=400, detail=str(e))


async def _run(fn, *a, **kw):
    """把**阻塞**的同步实现丢到线程池。

    这些实现会走文件系统：扫描最多 4000 个文件、逐个读 safetensors 头、
    给几千个文件建硬链接（外置盘上能跑几十秒）。原来直接 `_wrap(...)` 写在
    `async def` 里 → 整条事件循环被占住，期间编辑器的自动保存、ComfyUI 任务
    进度轮询、健康检查全部停摆（表现为"一点设置页整个应用就卡死"）。
    """
    try:
        return await run_in_threadpool(fn, *a, **kw)
    except mp.MpError as e:
        raise HTTPException(status_code=400, detail=str(e))


class PickBody(BaseModel):
    pass


class ScanBody(BaseModel):
    path: str
    classify_all: bool = False


class AddBody(BaseModel):
    path: str
    label: str = ""
    mode: str = "map"            # map | copy
    auto_classify: bool = True


class OpenBody(BaseModel):
    sub: str = ""                # ComfyUI/models 下的子目录（可空=打开 models 根）


@router.get("")
async def list_paths():
    return {"ok": True, "entries": await _run(mp.list_paths)}


@router.get("/yaml")
async def get_yaml_block():
    return {"ok": True, "block": (await _run(mp.read_yaml_block)) or ""}


@router.post("/pick")
async def pick_directory():
    """弹系统目录选择器（tkinter 原生对话框），返回用户选的绝对路径或 cancelled。

    ⚠️ 这个**故意**留在事件循环线程：Tk 有线程亲和性，换个线程建根窗口在
    Windows 上会偶发 "Tcl_AsyncDelete: async handler deleted by the wrong thread"
    直接崩进程。对话框是用户主动点开、注意力就在上面，短暂阻塞可接受。
    """
    sel = _wrap(mp.pick_directory)
    return {"ok": True, "path": sel or "", "cancelled": not sel}


@router.post("/scan")
async def scan(body: ScanBody):
    info = await _run(mp.scan_dir, body.path, body.classify_all)
    return {"ok": True, **info}


@router.post("")
async def add_path(body: AddBody):
    r = await _run(mp.add_path, body.path, body.label, body.mode, body.auto_classify)
    return {"ok": True, **r}


@router.delete("/{entry_id}")
async def remove_path(entry_id: str):
    return await _run(mp.remove_path, entry_id)


@router.post("/{entry_id}/refresh")
async def refresh_path(entry_id: str):
    return await _run(mp.refresh_path, entry_id)


@router.post("/open_comfyui_dir")
async def open_comfyui_dir(body: OpenBody):
    d = await _run(mp.comfyui_models_dir, body.sub)
    ok = await _run(mp.open_in_explorer, d)
    return {"ok": ok, "dir": str(d)}


@router.post("/open_comfyui_dir")
async def open_comfyui_dir(body: OpenBody):
    d = _wrap(mp.comfyui_models_dir, body.sub)
    ok = _wrap(mp.open_in_explorer, d)
    return {"ok": ok, "dir": str(d)}
