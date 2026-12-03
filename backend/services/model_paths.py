# -*- coding: utf-8 -*-
"""模型路径管理（第28批 / 任务 #73）

用户诉求（原话要点）：
  ① 模型可能在某个路径里 → 在设置里添加该路径，映射进 ComfyUI；也可以直接放进 ComfyUI。
  ② 路径不止一条——用户的模型可能是「散装」的，散落在一个盘的各个文件夹里；
     添加之后做「自动识别」，把每个文件映射到 ComfyUI 对应的文件夹
     （生图模型 → checkpoints/diffusion_models，解码器 → vae，LoRA → loras …）。

三个硬事实决定了实现方式（都实测过，见 docs/pitfalls.md）：
  A. ComfyUI 的模型映射是**按文件夹**的：`extra_model_paths.yaml` → `add_model_folder_path(类别, 目录)`，
     扫描时只按扩展名过滤、不看内容。所以「散装混放目录」不能直接映射，必须先按类别归好。
  B. 本机 ComfyUI（0.39.2）的 main.py 只读**单个** `extra_model_paths.yaml`（没有 glob、没有 include）
     → 我们必须写进那个文件。为不破坏用户已有内容与注释，用「标记块」外科式增删，块外字节保持原样。
  C. Windows 链接能力（非管理员、未开开发者模式）：文件符号链接**静默失效**（建出来 size:0 / islink:False）；
     跨卷硬链接失败（WinError 17）；**同卷硬链接可用**；目录 junction 可跨卷但要 cmd mklink。
     → 散装归位用「同卷硬链接镜像」：在被添加目录内建 `_content_studio_sorted/<类别>/`，
        零额外空间、秒级完成、删除映射时整目录清掉即可。

两种模式：
  - `map`（映射）：模型留在原处，只写 yaml 指过去。结构化目录直接映子目录；散装目录先建硬链接镜像再映。
  - `copy`（直放）：把模型放进 ComfyUI 自己的 models/。本项目不代拷几十 GB 大文件，
    而是给出「在文件管理器里打开目标目录」的能力 + 说明（用户自己拖，最稳）。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
from pathlib import Path
from typing import Optional

from config import COMFYUI_DIR, DATA_DIR

# ── 常量 ────────────────────────────────────────────────────────

STATE_FILE = DATA_DIR / "model_paths.json"

# 我们写进 extra_model_paths.yaml 的托管块标记（块外内容一律不动）
BLOCK_BEGIN = "# >>> content_studio managed (由「设置 → 模型路径」自动生成，请勿手改) >>>"
BLOCK_END = "# <<< content_studio managed <<<"

# ComfyUI 的类别名（folder_names_and_paths 的 key）
CANON_TYPES = [
    "checkpoints", "diffusion_models", "unet", "loras", "vae", "text_encoders",
    "clip", "clip_vision", "controlnet", "upscale_models", "embeddings",
    "style_models", "hypernetworks", "model_patches", "latent_upscale_models",
]

# 目录名别名 → 规范类别（用于判断「这个目录已经是结构化的」）
DIR_ALIASES = {
    "checkpoints": "checkpoints", "checkpoint": "checkpoints",
    "diffusion_models": "diffusion_models", "diffusion_model": "diffusion_models",
    "unet": "unet", "unets": "unet",
    "loras": "loras", "lora": "loras", "lycoris": "loras",
    "vae": "vae", "vaes": "vae",
    "text_encoders": "text_encoders", "text_encoder": "text_encoders",
    "clip": "clip", "clip_vision": "clip_vision",
    "controlnet": "controlnet", "controlnets": "controlnet", "control_net": "controlnet",
    "upscale_models": "upscale_models", "upscale_model": "upscale_models", "esrgan": "upscale_models",
    "embeddings": "embeddings", "embedding": "embeddings",
    "style_models": "style_models", "hypernetworks": "hypernetworks",
    "model_patches": "model_patches", "latent_upscale_models": "latent_upscale_models",
}

# 认作「模型文件」的扩展名（ComfyUI 各 loader 的并集 + 常见量化格式）
MODEL_EXTS = {
    ".safetensors", ".sft", ".ckpt", ".pt", ".pth", ".pt2", ".bin",
    ".gguf", ".onnx", ".pkl",
}

# 镜像目录名（建在被添加目录内 → 天然同卷，硬链接可用；删映射时整目录清掉）
SORTED_DIRNAME = "_content_studio_sorted"

MAX_SCAN_FILES = 4000          # 单次扫描文件数上限（防病态目录）
MAX_SCAN_DEPTH = 6             # 递归深度上限
PREVIEW_LIMIT = 400            # 预览返回给前端的文件条数上限


# ── 状态存取（data/ 用户数据区，升级永不触碰）─────────────────────

def load_state() -> list[dict]:
    f = Path(os.environ.get("CS_MODEL_PATHS_STATE", "").strip() or STATE_FILE)
    if not f.exists():
        return []
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return []
    entries = d.get("entries") if isinstance(d, dict) else d
    return [e for e in (entries or []) if isinstance(e, dict)]


def save_state(entries: list[dict]) -> None:
    f = Path(os.environ.get("CS_MODEL_PATHS_STATE", "").strip() or STATE_FILE)
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)


class MpError(Exception):
    """可读错误（路由层转 400 detail）"""


# ── safetensors 头分类器（打分制；.tmp/classify_v2.py 的正式版，全盘 61 文件 96.7% 准确）──

def _read_st_header(path: Path) -> Optional[dict]:
    """读 safetensors 头部 JSON（前 8 字节是小端 uint64 头长）。只读头，不碰权重。"""
    try:
        with open(path, "rb") as f:
            magic = f.read(8)
            if len(magic) < 8:
                return None
            n = struct.unpack("<Q", magic)[0]
            if n <= 0 or n > 200_000_000:
                return None
            return json.loads(f.read(n))
    except Exception:
        return None


def _feat_counts(keys: list[str]) -> dict:
    f = {k: 0 for k in (
        "diffusion", "cond_stage", "first_stage", "lora", "t5_encoder", "vae_enc",
        "clip_text", "clip_vision", "controlnet", "control_model", "dit_layer",
        "upscale", "llm_te",
    )}
    for k in keys:
        kl = k.lower()
        if ("lora_down" in kl or "lora_up" in kl or ".lora_a." in kl or ".lora_b." in kl
                or "lora_weight" in kl or kl.endswith(".alpha")):
            f["lora"] += 1
        if ("model.diffusion_model" in kl or "input_blocks" in kl or "output_blocks" in kl
                or "middle_block" in kl or "time_embed" in kl or "label_emb" in kl):
            f["diffusion"] += 1
        if "cond_stage_model" in kl:
            f["cond_stage"] += 1
        if "first_stage_model" in kl:
            f["first_stage"] += 1
        # T5：encoder.block.N / shared.weight / relative_attention_bias
        if (kl.startswith("encoder.block.") or "encoder.final_layer_norm" in kl
                or kl.startswith("shared.weight") or kl.startswith("encoder.embed_tokens")
                or kl.startswith("decoder.block.") or "relative_attention_bias" in kl):
            f["t5_encoder"] += 1
        # 独立 VAE：encoder.down / decoder.up / quant_conv
        if (re.match(r"^(encoder|decoder)\.(down|up|mid|conv_in|conv_out|norm)", kl)
                or kl.startswith("quant_conv") or kl.startswith("post_quant_conv")):
            f["vae_enc"] += 1
        # CLIP text
        if ("text_model" in kl or "token_embedding" in kl or "text_projection" in kl
                or "transformer.text" in kl or "transformer.resblocks" in kl):
            f["clip_text"] += 1
        # CLIP vision
        if ("vision_model" in kl or kl.startswith("visual.") or "vision_projection" in kl
                or "vision_tower" in kl):
            f["clip_vision"] += 1
        # ControlNet
        if "input_hint_block" in kl or "zero_convs" in kl or "zero_conv" in kl:
            f["controlnet"] += 1
        if kl.startswith("control_model.") or kl.startswith("controlnet."):
            f["control_model"] += 1
        # DiT（flux / z-image / sd3 / lumina / wan 等），含量化后改名的 layers.N.attention
        if ("double_blocks" in kl or "single_blocks" in kl or "img_in" in kl or "txt_in" in kl
                or "context_embedder" in kl or "joint_blocks" in kl
                or re.search(r"layers\.\d+\.(attention|feed_forward|adaln)", kl)):
            f["dit_layer"] += 1
        # 超分（ESRGAN 系）
        if re.search(r"body\.\d+\.(rdb|conv)", kl) or ("conv_first" in kl and "conv_body" in kl):
            f["upscale"] += 1
        # LLM 型 text encoder（qwen3 / gemma3 fp8 量化后只剩 model.layers.N.self_attn/mlp）
        if (re.search(r"(model\.)?layers\.\d+\.(self_attn|mlp|input_layernorm|post_attention_layernorm)", kl)
                or "embed_tokens" in kl or "lm_head" in kl):
            f["llm_te"] += 1
    return f


def _classify_st(header: dict) -> tuple[str, str]:
    keys = [k for k in header.keys() if k != "__metadata__"]
    f = _feat_counts(keys)
    meta = header.get("__metadata__") or {}
    arch = str(meta.get("modelspec.architecture", "")).lower()
    scores: dict[str, int] = {}

    # checkpoint = 扩散主干 + (cond_stage 或 first_stage) 三件套
    if f["diffusion"] > 0 and (f["cond_stage"] > 0 or f["first_stage"] > 0):
        scores["checkpoints"] = f["diffusion"] + f["cond_stage"] + f["first_stage"] + 100
    # 纯扩散 / DiT（无 cond_stage）
    dit = f["diffusion"] + f["dit_layer"]
    if dit > 0 and f["cond_stage"] == 0:
        scores["diffusion_models"] = dit + 50
    if f["lora"] > 0:
        scores["loras"] = f["lora"] + 80
    if arch and ("lora" in arch or "lycoris" in arch):
        scores["loras"] = scores.get("loras", 0) + 200
    te = f["t5_encoder"] + f["clip_text"]
    if te > 0 and f["diffusion"] == 0:
        scores["text_encoders"] = te + 40
    if f["llm_te"] > 0 and f["diffusion"] == 0 and f["dit_layer"] == 0:
        scores["text_encoders"] = max(scores.get("text_encoders", 0), f["llm_te"] + 40)
    if f["clip_vision"] > 0 and f["diffusion"] == 0:
        scores["clip_vision"] = f["clip_vision"] + 40
    if f["controlnet"] > 0:
        scores["controlnet"] = f["controlnet"] + f["diffusion"] + 200
    if f["control_model"] > 0 and f["cond_stage"] == 0 and f["first_stage"] == 0:
        scores["controlnet"] = max(scores.get("controlnet", 0), f["control_model"] + 300)
    if f["first_stage"] > 0 and f["diffusion"] == 0:
        scores["vae"] = f["first_stage"] + 40
    if f["vae_enc"] > 0 and f["diffusion"] == 0 and f["t5_encoder"] == 0:
        scores["vae"] = max(scores.get("vae", 0), f["vae_enc"] + 40)
    if f["upscale"] > 0 and f["diffusion"] == 0:
        scores["upscale_models"] = f["upscale"] + 40

    if not scores:
        return "unknown", "头部无已知结构特征"
    best = max(scores, key=scores.get)
    return best, (f"diffusion={f['diffusion']} dit={f['dit_layer']} cond={f['cond_stage']} "
                  f"first={f['first_stage']} lora={f['lora']} t5={f['t5_encoder']} "
                  f"clip={f['clip_text']} vis={f['clip_vision']} cn={f['controlnet']} vae={f['vae_enc']}")


# 文件名提示（GGUF/pt 等头部不可靠时兜底；也用于覆盖弱内容判定）
NAME_HINTS = [
    (r"lora|lycoris|locon|loha", "loras"),
    (r"vae(?![a-z])|-vae|_vae|vae-", "vae"),
    (r"clip[-_ ]?vision|vision[-_]?clip", "clip_vision"),
    (r"controlnet|control[-_]net|instantid|ip2p|canny|openpose|depth|tile|lineart|mlsd|shuffle|scribble|softedge|normalbae", "controlnet"),
    (r"t5|clip[-_ ]?[lg]\b|clip_l|clip_g|qwen|umt5|text[-_]encoder|prompt[-_]travel|gemma", "text_encoders"),
    (r"esrgan|realesrgan|swinir|4x[-_]|upscale|superres|ultrasharp", "upscale_models"),
    (r"wan2|wan[-_]?\d|minimax|hunyuan[-_]?video|hunyuan_3d|ltxv|mochi|cogvideo|\bdit\b|unet", "diffusion_models"),
    (r"z[-_ ]?image|flux|sdxl|sd_xl|pony|animagine|illustrious|checkpoint|dreamshaper|rev[-_]?animated|anything", "checkpoints"),
]
# 内容判定弱（unknown / diffusion_models）时，文件名强提示可覆盖的类别
NAME_OVERRIDE_OK = {"controlnet", "loras", "clip_vision", "upscale_models"}


def _name_hint(path: Path) -> Optional[str]:
    n = path.name.lower()
    for pat, folder in NAME_HINTS:
        if re.search(pat, n):
            return folder
    return None


def classify_file(path: Path) -> tuple[str, str]:
    """返回 (类别, 依据)。类别可能是 'unknown'。"""
    ext = path.suffix.lower()
    hint = _name_hint(path)
    if ext in (".safetensors", ".sft"):
        h = _read_st_header(path)
        if h:
            t, why = _classify_st(h)
            if hint and hint in NAME_OVERRIDE_OK and t in ("unknown", "diffusion_models"):
                return hint, f"文件名强提示覆盖（内容判为 {t}）；{why}"
            return t, why
    if hint:
        return hint, f"文件名匹配（ext={ext}）"
    return "unknown", f"无头部信息且文件名无提示（ext={ext}）"


# ── 扫描 ────────────────────────────────────────────────────────

def _iter_model_files(root: Path, skip_sorted: bool = True):
    """递归产出模型文件（限深限量，跳过我们自己的镜像目录）。"""
    root_str = str(root)
    count = 0
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        cur, depth = stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    if count >= MAX_SCAN_FILES:
                        return
                    p = Path(e.path)
                    if e.is_dir(follow_symlinks=False):
                        if skip_sorted and e.name == SORTED_DIRNAME:
                            continue
                        if e.name.startswith(".") or e.name in ("__pycache__",):
                            continue
                        if depth + 1 <= MAX_SCAN_DEPTH:
                            stack.append((p, depth + 1))
                    elif e.is_file(follow_symlinks=True):
                        if p.suffix.lower() in MODEL_EXTS:
                            count += 1
                            try:
                                size = e.stat(follow_symlinks=False).st_size
                            except Exception:
                                size = 0
                            yield p, size
        except (PermissionError, OSError):
            continue


def _detect_structured(root: Path) -> dict[str, str]:
    """找出一级子目录里「名字就是 ComfyUI 类别且里面有模型文件」的：{规范类别: 相对子目录名}"""
    found: dict[str, str] = {}
    try:
        with os.scandir(root) as it:
            subs = [e for e in it if e.is_dir(follow_symlinks=False) and e.name != SORTED_DIRNAME]
    except (PermissionError, OSError):
        return found
    for e in subs:
        canon = DIR_ALIASES.get(e.name.lower())
        if not canon:
            continue
        has = False
        try:
            with os.scandir(e.path) as it2:
                for f in it2:
                    if f.is_file(follow_symlinks=True) and Path(f.path).suffix.lower() in MODEL_EXTS:
                        has = True
                        break
                    if f.is_dir(follow_symlinks=False):   # 允许再套一层（如 checkpoints/sdxl/x.safetensors）
                        has = True
                        break
        except (PermissionError, OSError):
            continue
        if has:
            found[canon] = e.name
    return found


def scan_dir(path_str: str, classify_all: bool = False) -> dict:
    """扫描一个目录，给出「结构化 or 散装」判断 + 分类预览。

    classify_all=False 时只分类前 60 个文件（快，给前端预览）；True 时全量分类（映射前用）。
    """
    root = Path(path_str)
    if not root.exists():
        raise MpError(f"路径不存在：{path_str}")
    if not root.is_dir():
        raise MpError(f"不是目录：{path_str}")

    structured = _detect_structured(root)
    files: list[dict] = []
    total_size = 0
    type_count: dict[str, int] = {}
    for i, (p, size) in enumerate(_iter_model_files(root)):
        total_size += size
        rel = p.relative_to(root).as_posix()
        if classify_all or i < 60:
            t, why = classify_file(p)
        else:
            t, why = None, "（预览未分类）"
        if t:
            type_count[t] = type_count.get(t, 0) + 1
        files.append({"rel": rel, "name": p.name, "size": size, "type": t, "why": why})

    # 判定：一级子目录已按类别分好 → 结构化；否则散装
    loose = [f for f in files if "/" not in f["rel"]]        # 直接躺在根下的
    mode = "structured" if structured else "scattered"
    return {
        "path": str(root),
        "mode": mode,
        "structured_map": structured,      # {类别: 子目录名}
        "file_count": len(files),
        "total_size": total_size,
        "type_count": type_count,
        "root_level_count": len(loose),
        "truncated": len(files) >= MAX_SCAN_FILES,
        "files": files[:PREVIEW_LIMIT],
    }


# ── 硬链接镜像（散装归位）─────────────────────────────────────────

def _same_volume(a: Path, b: Path) -> bool:
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        # 退化为盘符比较（Windows）
        return (str(a)[:2].lower() == str(b)[:2].lower())


def build_mirror(root: Path, plan: Optional[dict] = None) -> tuple[Path, dict, list[str]]:
    """在 root 内建 `_content_studio_sorted/<类别>/<文件>` 硬链接镜像。

    返回 (镜像目录, {类别: 文件数}, 问题列表)。
    plan 为 None 时现场全量分类。同名冲突加数字后缀。
    """
    mirror = root / SORTED_DIRNAME
    if plan is None:
        plan = {}
        for p, _size in _iter_model_files(root):
            t, _why = classify_file(p)
            plan[p.relative_to(root).as_posix()] = t

    counts: dict[str, int] = {}
    problems: list[str] = []
    for rel, t in plan.items():
        if t in (None, "unknown", "error"):
            problems.append(f"{rel} → 无法自动识别类别，已跳过（可手动放到 ComfyUI/models 下）")
            continue
        src = root / rel
        if not src.exists():
            problems.append(f"{rel} → 源文件不存在，已跳过")
            continue
        dst_dir = mirror / t
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        n = 1
        while dst.exists():
            # 已存在：若是同一文件的硬链接（inode 相同）则视为已建好，否则换名
            try:
                if os.path.samefile(dst, src):
                    break
            except OSError:
                pass
            dst = dst_dir / f"{src.stem}__{n}{src.suffix}"
            n += 1
        if dst.exists():
            try:
                if os.path.samefile(dst, src):
                    counts[t] = counts.get(t, 0) + 1
                    continue
            except OSError:
                pass
        try:
            os.link(src, dst)          # 同卷硬链接：零空间、秒级
            counts[t] = counts.get(t, 0) + 1
        except OSError as e:
            problems.append(f"{rel} → 建硬链接失败（{e}），已跳过")
    return mirror, counts, problems


def remove_mirror(root: Path) -> int:
    """删掉镜像目录，返回删掉的文件数（只删我们自己建的目录名，绝不动别的）。"""
    mirror = root / SORTED_DIRNAME
    if not mirror.exists() or not mirror.is_dir():
        return 0
    n = sum(1 for _p, _s in _iter_model_files(mirror, skip_sorted=False))
    shutil.rmtree(mirror, ignore_errors=True)
    return n


# ── extra_model_paths.yaml 托管块读写 ─────────────────────────────

def yaml_path() -> Path:
    env = os.environ.get("CS_EXTRA_MODEL_PATHS_YAML", "").strip()
    if env:   # 测试/探针可重定向，避免动真配置
        return Path(env)
    if not COMFYUI_DIR:
        raise MpError("未检测到 ComfyUI 目录（config.COMFYUI_DIR 为空），无法写模型映射")
    return Path(COMFYUI_DIR) / "extra_model_paths.yaml"


def _render_block(entries: list[dict]) -> str:
    """把 map 模式的条目渲染成 yaml 文本块（只渲染已生效的 mapping）。
    块 key 用稳定的 entry id（mp1/mp2…），不用枚举序号——删一条不会让其他条目的
    yaml key 平移（ComfyUI 侧的映射身份保持稳定）。"""
    lines = [BLOCK_BEGIN]
    for e in entries:
        if e.get("mode") != "map":
            continue
        mapping = e.get("mapping") or {}
        if not mapping:
            continue
        base = str(e.get("effective_base") or e.get("path")).replace("\\", "/")
        lines.append(f"content_studio_{e.get('id', 'x')}:")
        lines.append(f"    base_path: {base}")
        for canon, rel in sorted(mapping.items()):
            rel = str(rel).replace("\\", "/")
            lines.append(f"    {canon}: {rel}")
        lines.append(f"    # 来源：{str(e.get('path')).replace(chr(92), '/')}")
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def write_yaml(entries: list[dict]) -> dict:
    """外科式写托管块：块外内容（含用户注释）保持原样。返回 {created, had_block, path}"""
    yp = yaml_path()
    block = _render_block(entries)
    had_block = False
    created = not yp.exists()
    original = None
    if created:
        text = block            # 全新文件 = 只有托管块（bug 修复：首建时曾写 0 字节）
    else:
        original = yp.read_text(encoding="utf-8")
        text = original
        if BLOCK_BEGIN in text:
            had_block = True
            head, _, rest = text.partition(BLOCK_BEGIN)
            _, _, tail = rest.partition(BLOCK_END)
            text = head.rstrip("\n")
            text = (text + "\n\n" if text else "") + block + tail.lstrip("\n")
        else:
            text = text.rstrip("\n")
            text = (text + "\n\n" if text else "") + block
    tmp = yp.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    # 先校验、再落地：旧实现是 # 先 os.replace 再校验，失败时抛「已放弃本次修改」
    # 但文件**早被覆盖了** —— 用户拿到一句假话，ComfyUI 下次启动直接读不进配置。
    try:
        import yaml as _yaml
        _yaml.safe_load(text)
    except Exception as e:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        raise MpError(f"生成的 yaml 不合法，本次修改没有落盘（原配置文件未动）：{e}")
    os.replace(tmp, yp)
    return {"created": created, "had_block": had_block, "path": str(yp)}


def read_yaml_block() -> Optional[str]:
    yp = yaml_path()
    if not yp.exists():
        return None
    text = yp.read_text(encoding="utf-8")
    if BLOCK_BEGIN not in text:
        return None
    head, _, rest = text.partition(BLOCK_BEGIN)
    body, _, _tail = rest.partition(BLOCK_END)
    return BLOCK_BEGIN + body + BLOCK_END


# ── 对外动作 ─────────────────────────────────────────────────────

def _next_id(entries: list[dict]) -> str:
    used = {e.get("id") for e in entries}
    n = 1
    while f"mp{n}" in used:
        n += 1
    return f"mp{n}"


def add_path(path_str: str, label: str = "", mode: str = "map", auto_classify: bool = True) -> dict:
    """添加一条模型路径。

    mode='map'  ：模型留在原处，写 yaml 映射进 ComfyUI。
                  结构化目录 → 直接映子目录；散装目录 → 建硬链接镜像后映镜像。
    mode='copy' ：只登记 + 告诉用户目标目录在哪（本项目不代拷几十 GB）。
    """
    path_str = (path_str or "").strip().strip('"')
    if not path_str:
        raise MpError("路径为空")
    mode = (mode or "map").strip().lower()
    if mode not in ("map", "copy"):
        # 旧写法不校验：传 "MAP"/"foo" 都会静默按 map 走（用户以为选了直放，其实改了别人的 yaml）
        raise MpError(f"未知的添加模式：{mode}（只能是 map 或 copy）")
    root = Path(path_str)
    if not root.is_absolute():
        raise MpError(f"请用绝对路径：{path_str}")
    if not root.exists():
        raise MpError(f"路径不存在：{path_str}")
    if not root.is_dir():
        raise MpError(f"不是目录：{path_str}")

    entries = load_state()
    norm = str(root.resolve()).lower()
    for e in entries:
        if str(Path(e.get("path", "")).resolve()).lower() == norm:
            raise MpError(f"这条路径已经添加过了：{e.get('path')}")

    entry: dict = {
        "id": _next_id(entries),
        "path": str(root),
        "label": (label or "").strip() or root.name,
        "mode": mode,
        "mapping": {},
        "effective_base": "",
        "mirror": "",
        "file_count": 0,
        "total_size": 0,
        "problems": [],
        "structured": False,
    }

    info = scan_dir(str(root), classify_all=True)
    entry["file_count"] = info["file_count"]
    entry["total_size"] = info["total_size"]
    entry["structured"] = bool(info["structured_map"])

    if mode == "copy":
        entry["note"] = "直放模式：模型由你自己拷进 ComfyUI/models/ 下对应类别目录（本工具只登记与开目录）"
        entries.append(entry)
        save_state(entries)
        write_yaml(entries)
        return {"entry": entry, "yaml": None, "restart_needed": False}

    if info["structured_map"]:
        # 结构化：直接把子目录映过去，不动用户任何文件
        entry["mapping"] = dict(info["structured_map"])
        entry["effective_base"] = str(root)
        leftover = info["root_level_count"]
        if leftover and auto_classify:
            # 根下还散着一些文件 → 额外建镜像补上（与结构化映射并存）
            mirror, counts, problems = build_mirror(root)
            if counts:
                entry["mirror"] = str(mirror)
                for t, c in counts.items():
                    entry["mapping"].setdefault(t, f"{SORTED_DIRNAME}/{t}")
                entry.setdefault("problems", []).extend(problems)
                entry["mirror_count"] = counts
        elif leftover:
            entry.setdefault("problems", []).append(
                f"根目录下还有 {leftover} 个散装文件未映射（关闭了自动识别）")
    else:
        if not auto_classify:
            raise MpError("这个目录是散装混放的，必须开启「自动识别」才能映射（否则 ComfyUI 按文件夹扫会认错类别）")
        mirror, counts, problems = build_mirror(root)
        if not counts:
            raise MpError("没有成功归位任何文件：" + ("；".join(problems[:3]) or "目录里没有可识别的模型文件"))
        entry["mirror"] = str(mirror)
        entry["mirror_count"] = counts
        entry["mapping"] = {t: f"{SORTED_DIRNAME}/{t}" for t in counts}
        entry["effective_base"] = str(root)
        entry["problems"] = problems

    entries.append(entry)
    save_state(entries)
    yres = write_yaml(entries)
    return {"entry": entry, "yaml": yres, "restart_needed": True}


def remove_path(entry_id: str) -> dict:
    entries = load_state()
    target = next((e for e in entries if e.get("id") == entry_id), None)
    if not target:
        raise MpError(f"没有这条记录：{entry_id}")
    removed_files = 0
    if target.get("mirror"):
        try:
            removed_files = remove_mirror(Path(target["path"]))
        except Exception:
            pass
    entries = [e for e in entries if e.get("id") != entry_id]
    save_state(entries)
    yres = write_yaml(entries)
    return {"ok": True, "removed_mirror_files": removed_files, "yaml": yres, "restart_needed": True}


def refresh_path(entry_id: str) -> dict:
    """重新识别（用户往源目录里新加了模型 → 重建镜像 + 重写 yaml）。"""
    entries = load_state()
    target = next((e for e in entries if e.get("id") == entry_id), None)
    if not target:
        raise MpError(f"没有这条记录：{entry_id}")
    root = Path(target["path"])
    if not root.exists():
        raise MpError(f"路径已不存在（外置盘没接？）：{root}")
    if target.get("mirror"):
        remove_mirror(root)
    info = scan_dir(str(root), classify_all=True)
    mapping = dict(info["structured_map"]) if info["structured_map"] else {}
    target["file_count"] = info["file_count"]
    target["total_size"] = info["total_size"]
    target["structured"] = bool(info["structured_map"])
    if not mapping or info["root_level_count"]:
        mirror, counts, problems = build_mirror(root)
        if counts:
            target["mirror"] = str(mirror)
            target["mirror_count"] = counts
            for t in counts:
                mapping.setdefault(t, f"{SORTED_DIRNAME}/{t}")
        target["problems"] = problems
    else:
        target["problems"] = []
    target["mapping"] = mapping
    target["effective_base"] = str(root)
    save_state(entries)
    yres = write_yaml(entries)
    return {"entry": target, "yaml": yres, "restart_needed": True}


def list_paths() -> list[dict]:
    entries = load_state()
    out = []
    for e in entries:
        d = dict(e)
        d["path_exists"] = Path(e.get("path", "")).exists()
        out.append(d)
    return out


def comfyui_models_dir(sub: str = "") -> Path:
    if not COMFYUI_DIR:
        raise MpError("未检测到 ComfyUI 目录")
    p = Path(COMFYUI_DIR) / "models"
    if sub:
        sub = sub.strip().strip("/\\")
        if sub and not re.match(r"^[A-Za-z0-9_\-. ]+$", sub):
            raise MpError(f"非法子目录名：{sub}")
        p = p / sub
    return p


def open_in_explorer(path: Path) -> bool:
    """在系统文件管理器里打开目录（Windows explorer / macOS open / Linux xdg-open）。"""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif os.uname().sysname == "Darwin":  # type: ignore[attr-defined]
            os.system(f'open "{path}"')
        else:
            os.system(f'xdg-open "{path}"')
        return True
    except Exception:
        return False


def pick_directory() -> Optional[str]:
    """弹系统目录选择器（tkinter）。返回选中路径或 None（取消）。

    本项目是「浏览器里的本地 Web 应用」，前端拿不到真实文件系统路径，
    所以目录选择必须由后端弹原生对话框。无显示环境时抛 MpError。
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as e:
        raise MpError(f"当前 Python 环境没有 tkinter，无法弹目录选择器：{e}")
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        sel = filedialog.askdirectory(title="选择模型所在文件夹", parent=root)
        root.destroy()
    except Exception as e:
        raise MpError(f"目录选择器打开失败：{e}")
    sel = (sel or "").strip()
    return sel or None
