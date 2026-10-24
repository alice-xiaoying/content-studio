# -*- coding: utf-8 -*-
"""用户设置镜像（P4/S2：localStorage → data/user_settings.json）

背景（v3.1-upgrade-strategy.md §1）：浏览器 localStorage 只在本机本浏览器里，
换电脑 / 清缓存 / 换浏览器即失——自建组件库、AI 工作流画布、微信密钥、界面偏好
全在里面。P4 把这些键镜像到 `data/user_settings.json`（升级永不触碰的用户数据区），
前端仍读写 localStorage 作本地缓存（离线可用、零行为变化），后端只作持久层。

设计：
- 通用 KV，不逐个键定制——前端受管键白名单由前端自己维护（utils/userSettings.js）。
- 落盘原子写（tmp + os.replace），防半截 JSON。
- `wx_secret` 落盘前混淆（与 routes/settings.py 同一思路：防肉眼直读，非绝对安全）。
- 操作日志（content_studio_oplog*）**故意不搬**：它是诊断缓存，语义即本地临时数据，
  且按文章分组带索引，搬过去复杂度远大于收益（决策记录见 strategy §16）。

结构：{ "<key>": <任意 JSON 值>, ... }
"""
import base64
import json
import os
import re
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from config import DATA_DIR

router = APIRouter(prefix="/api/user_settings", tags=["用户设置镜像"])

USER_SETTINGS_FILE = DATA_DIR / "user_settings.json"

# 键名闸：只受管前端约定键，防路径穿越/垃圾键把文件撑坏
_KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
# 落盘前混淆的敏感键（与 settings.py 的 _XOR_SEED 一致，保持同一套口令）
_SECRET_KEYS = {"wx_secret"}
_XOR_SEED = b"ContentStudio#2026@pack"


def _obf(s: str) -> str:
    raw = s.encode("utf-8")
    out = bytes(b ^ _XOR_SEED[i % len(_XOR_SEED)] for i, b in enumerate(raw))
    return "enc:" + base64.b64encode(out).decode("ascii")


def _deobf(s: str) -> str:
    if not isinstance(s, str) or not s.startswith("enc:"):
        return s
    raw = base64.b64decode(s[4:])
    out = bytes(b ^ _XOR_SEED[i % len(_XOR_SEED)] for i, b in enumerate(raw))
    return out.decode("utf-8")


def _load_all() -> dict:
    if not USER_SETTINGS_FILE.exists():
        return {}
    try:
        d = json.loads(USER_SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(d, dict):
        return {}
    for k in _SECRET_KEYS:
        if isinstance(d.get(k), str):
            d[k] = _deobf(d[k])
    return d


def _save_all(d: dict) -> None:
    out = dict(d)
    for k in _SECRET_KEYS:
        if isinstance(out.get(k), str) and out[k]:
            out[k] = _obf(out[k])
    tmp = USER_SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, USER_SETTINGS_FILE)


class ValueBody(BaseModel):
    value: object = None


@router.get("")
async def get_all():
    return {"ok": True, "data": _load_all()}


@router.put("/{key}")
async def put_key(key: str, body: ValueBody = Body(...)):
    if not _KEY_RE.match(key):
        raise HTTPException(status_code=400, detail=f"非法键名：{key}")
    d = _load_all()
    d[key] = body.value
    _save_all(d)
    return {"ok": True, "key": key}


@router.delete("/{key}")
async def delete_key(key: str):
    if not _KEY_RE.match(key):
        raise HTTPException(status_code=400, detail=f"非法键名：{key}")
    d = _load_all()
    existed = key in d
    if existed:
        del d[key]
        _save_all(d)
    return {"ok": True, "key": key, "existed": existed}
