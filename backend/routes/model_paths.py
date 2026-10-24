# -*- coding: utf-8 -*-
"""模型路径管理路由（第28批 / 任务 #73）

设置页「本地ComfyUI」tab 的模型路径卡片后端：
  - 添加路径（映射 / 直放两种模式；散装目录自动识别归类 + 同卷硬链接镜像）
  - 弹原生目录选择器（tkinter，本项目是本地 Web 应用，前端拿不到真实路径）
  - 写 ComfyUI/extra_model_paths.yaml 托管块（块外用户内容不动）
  - 删除 / 重新识别 / 在文件管理器打开目标目录
"""
from fastapi import APIRouter
from pydantic import BaseModel

from services import model_paths as mp

router = APIRouter(prefix="/api/model_paths", tags=["模型路径管理"])


def _wrap(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except mp.MpError as e:
        from fastapi import HTTPException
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
    return {"ok": True, "entries": _wrap(mp.list_paths)}


@router.get("/yaml")
async def get_yaml_block():
    return {"ok": True, "block": _wrap(mp.read_yaml_block) or ""}


@router.post("/pick")
async def pick_directory():
    """弹系统目录选择器（tkinter 原生对话框），返回用户选的绝对路径或 cancelled。"""
    sel = _wrap(mp.pick_directory)
    return {"ok": True, "path": sel or "", "cancelled": not sel}


@router.post("/scan")
async def scan(body: ScanBody):
    info = _wrap(mp.scan_dir, body.path, body.classify_all)
    return {"ok": True, **info}


@router.post("")
async def add_path(body: AddBody):
    r = _wrap(mp.add_path, body.path, body.label, body.mode, body.auto_classify)
    return {"ok": True, **r}


@router.delete("/{entry_id}")
async def remove_path(entry_id: str):
    return _wrap(mp.remove_path, entry_id)


@router.post("/{entry_id}/refresh")
async def refresh_path(entry_id: str):
    return _wrap(mp.refresh_path, entry_id)


@router.post("/open_comfyui_dir")
async def open_comfyui_dir(body: OpenBody):
    d = _wrap(mp.comfyui_models_dir, body.sub)
    ok = _wrap(mp.open_in_explorer, d)
    return {"ok": ok, "dir": str(d)}
