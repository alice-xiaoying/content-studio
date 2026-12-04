# -*- coding: utf-8 -*-
"""设置接口：运行时配置（P1 起存 data/settings.json，升级永不触碰）
- 密钥类字段（deepseek_key / siliconflow_key / models[].api_key）落盘前简单混淆，
  读取时解密（非绝对安全，防直接肉眼可见；分发版不携带任何真实 Key）
- 结构：
    deepseek_key / siliconflow_key / base_url / model   ← 旧版单 Key 配置（兼容）
    siliconflow_image_model / image_method / siliconflow_enabled / agent_model / agent_base_url  ← 云端生图/Agent 扩展
    models[]      ← 多模型注册表 [{id,name,provider,model_name,api_key,base_url,enabled,priority}]
    functions{}   ← 功能-模型绑定 {function_name:{default_model,available_models:[],settings:{}}}
"""
import json, base64, os
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel

from config import DATA_DIR

router = APIRouter(prefix="/api/settings", tags=["设置"])

# P1 数据分家：settings.json 是用户数据（含 Key），迁至 data/（升级永不触碰）；
# 旧位置 backend/settings.json 由 migrate_data.py 首次启动自动搬迁。
SETTINGS_FILE = DATA_DIR / "settings.json"

DEFAULT_SETTINGS = {
    "deepseek_key": "",
    "siliconflow_key": "",
    "base_url": "",  # API 地址（空=用 config.py 默认；可填任意 OpenAI 兼容地址）
    "model": "",  # 空=用 config.py 默认
    # 云端生图 / Agent 扩展（供旧面板与新面板共用）
    "siliconflow_image_model": "",
    "image_method": "auto",  # auto / comfyui / siliconflow
    "siliconflow_enabled": True,
    "agent_model": "",
    "agent_base_url": "",
    # v2 多模型注册表 + 功能绑定
    "models": [],
    "functions": {},
}

# 简单混淆（防止文件里直接看到完整 Key；非绝对安全，够用）
_XOR_SEED = b"ContentStudio#2026@pack"
_FIELDS = ("deepseek_key", "siliconflow_key")


def _obf(s: str) -> str:
    raw = s.encode("utf-8")
    out = bytes(b ^ _XOR_SEED[i % len(_XOR_SEED)] for i, b in enumerate(raw))
    return "enc:" + base64.b64encode(out).decode("ascii")


def _deobf(s: str) -> str:
    if not s.startswith("enc:"):
        return s  # 兼容旧明文
    raw = base64.b64decode(s[4:])
    out = bytes(b ^ _XOR_SEED[i % len(_XOR_SEED)] for i, b in enumerate(raw))
    return out.decode("utf-8")


def _load():
    if SETTINGS_FILE.exists():
        try:
            d = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        # 解密顶层密钥字段
        for f in _FIELDS:
            if d.get(f):
                d[f] = _deobf(d[f])
        # 解密 models[] 里每个 api_key
        for m in d.get("models") or []:
            if m.get("api_key"):
                m["api_key"] = _deobf(m["api_key"])
        return {**DEFAULT_SETTINGS, **d, "models": d.get("models") or [], "functions": d.get("functions") or {}}
    return dict(DEFAULT_SETTINGS)


def _save(d):
    out = dict(d)
    # 加密顶层密钥字段
    for f in _FIELDS:
        if out.get(f):
            out[f] = _obf(out[f])
    # 加密 models[] api_key（跳过空值）
    models_out = []
    for m in out.get("models") or []:
        m2 = dict(m)
        if m2.get("api_key"):
            m2["api_key"] = _obf(m2["api_key"])
        models_out.append(m2)
    out["models"] = models_out
    out["functions"] = out.get("functions") or {}
    # 原子写：这是**唯一存着所有模型 Key 和功能绑定的文件**。
    # 直接 write_text 覆盖，写到一半崩溃/断电就是半截 JSON；
    # `_load()` 解析失败会静默返回 {}，用户下次一保存就用默认值
    # 把 Key、模型注册表、功能绑定全部覆盖掉（等于一次性清空）。
    # 先写 .tmp 再 os.replace（同盘原子），任何时刻磁盘上都是一份完整文件。
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SETTINGS_FILE)


def get_runtime_setting(key: str, default: str = ""):
    """供 AiService 读取运行时配置（key 空则用默认）"""
    d = _load()
    v = d.get(key)
    return v if v not in (None, "") else default


def _mask(k):
    return (k[:4] + "****" + k[-4:]) if k and len(k) > 8 else (("****" + k[-2:]) if k else "")


def mask_matches(masked: str, real: str) -> bool:
    """判断前端回传的掩码是否等于真实 key 的掩码（避免把掩码当真 key 存回去）"""
    if not masked or not real:
        return False
    return masked == _mask(real) or masked.startswith("****")


class AISettingsRequest(BaseModel):
    deepseek_key: str = ""
    siliconflow_key: str = ""
    base_url: str = ""
    model: str = ""
    siliconflow_image_model: str = ""
    image_method: str = ""
    siliconflow_enabled: bool = None
    agent_model: str = ""
    agent_base_url: str = ""


@router.get("/ai")
async def get_ai_settings():
    from config import DEEPSEEK_API_KEY, SILICONFLOW_API_KEY, DEEPSEEK_MODEL, DEEPSEEK_BASE_URL, SILICONFLOW_IMAGE_MODEL
    d = _load()
    dk = d.get("deepseek_key") or DEEPSEEK_API_KEY
    sk = d.get("siliconflow_key") or SILICONFLOW_API_KEY
    model = d.get("model") or DEEPSEEK_MODEL
    base = d.get("base_url") or DEEPSEEK_BASE_URL
    src = "settings.json" if d.get("deepseek_key") else ("config.py" if DEEPSEEK_API_KEY else "未配置")
    return {
        "deepseek_key": _mask(dk),
        "siliconflow_key": _mask(sk),
        "base_url": base,
        "model": model,
        "configured": bool(dk),
        "source": src,
        "siliconflow_image_model": d.get("siliconflow_image_model") or SILICONFLOW_IMAGE_MODEL,
        "image_method": d.get("image_method", "auto"),
        "siliconflow_enabled": bool(d.get("siliconflow_enabled", True)),
        "agent_model": d.get("agent_model") or model,
        "agent_base_url": d.get("agent_base_url") or base,
    }


@router.post("/ai")
async def save_ai_settings(data: AISettingsRequest):
    d = _load()
    if data.deepseek_key:
        d["deepseek_key"] = data.deepseek_key.strip()
    if data.siliconflow_key:
        d["siliconflow_key"] = data.siliconflow_key.strip()
    if data.base_url:
        d["base_url"] = data.base_url.strip()
    if data.model:
        d["model"] = data.model.strip()
    if data.siliconflow_image_model:
        d["siliconflow_image_model"] = data.siliconflow_image_model.strip()
    if data.image_method:
        d["image_method"] = data.image_method.strip()
    if data.siliconflow_enabled is not None:
        d["siliconflow_enabled"] = bool(data.siliconflow_enabled)
    if data.agent_model:
        d["agent_model"] = data.agent_model.strip()
    if data.agent_base_url:
        d["agent_base_url"] = data.agent_base_url.strip()
    _save(d)
    return {"ok": True, "message": "已保存"}
