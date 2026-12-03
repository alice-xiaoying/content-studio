# -*- coding: utf-8 -*-
"""环境完整性自检 (Content Studio 环境自检)

只检查、不安装、不启动任何服务。目标：
  1. 完全：按"实际会用到的环境"逐条核对依赖，不漏也不误报；
  2. 不重复下载：发现本机已有可用环境时，只修路径，不重装；
  3. 环境被移动/失效时先提示，并给出可选修复方式。

用法:
    .venv\\Scripts\\python.exe backend\\env_check.py [--root <包根>] [--plan <输出文件>]

--plan 写出的补装计划（供 start.bat fix 与面板按钮使用）:
    STEPS=core,ai,comfy,sam    需要补装的组（空 = 不需要下载任何东西）
    LINK=<python 路径>          建议把环境路径写回指针文件（不下载）
    NOTE=...

退出码: 0 = 全部必需项都在；1 = 有缺失项
"""
from __future__ import annotations

import argparse
import glob
import importlib.metadata as md
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

OK = "  [OK]   "
BAD = "  [缺失] "
WARN = "  [注意] "
REQ_LINE = re.compile(r"^\s*([A-Za-z0-9_.\-]+)")

COMFY_PROBE = ["torch", "torchvision", "safetensors", "aiohttp", "yaml", "einops",
               "transformers", "numpy", "cv2", "scipy"]
SAM_MODULES = ["omegaconf", "hydra", "iopath"]
# 这些包 ComfyUI 只在特定节点用到，缺了只提示、不算"必须补装"
OPTIONAL_DISTS = {"torchaudio"}

problems = []
notes = []
plan_steps = []
plan_link = ""


def run(py, code, timeout=300):
    try:
        r = subprocess.run([str(py), "-c", code], capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 99, str(e)


def print_head(title, sub):
    print("=" * 72)
    print(" %s" % title)
    print(" %s" % sub)
    print("=" * 72)


def ok(m):
    print(OK + m)


def bad(cat, m, fix=""):
    print(BAD + m)
    problems.append((cat, m, fix))


def warn(m):
    print(WARN + m)
    notes.append(m)


def dists_of(py):
    code = ("import importlib.metadata as m,json;"
            "print('DISTS'+json.dumps({(d.metadata['Name'] or '').lower().replace('-','_'):d.version "
            "for d in m.distributions()}))")
    rc, out = run(py, code)
    for line in reversed(out.splitlines()):
        if line.startswith("DISTS"):
            try:
                return json.loads(line[5:])
            except Exception:
                return {}
    return {}


def reqs_of(path):
    out = []
    p = Path(path)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = REQ_LINE.match(line)
        if m:
            out.append(m.group(1))
    return out


def missing_dist_names(dists, req_file):
    return [n for n in reqs_of(req_file) if n.lower().replace("-", "_") not in dists]


def missing_modules(py, mods):
    """一次子进程查完所有模块。

    旧实现是 `for m in mods: run(py, "importlib.util.find_spec(...)")` ——
    COMFY_PROBE 有 10 个模块、每个候选环境都要查一遍，而每次 `run` 都要冷启动
    一个 Python 解释器（0.5~1.5s）。6 个候选环境 = 60 次进程启动，
    用户在面板上点「环境自检」要干等半分钟，很容易被当成卡死。
    """
    mods = list(mods or [])
    if not mods:
        return []
    code = (
        "import importlib.util as u\n"
        "ms=%r\n"
        "def miss(m):\n"
        "    try:\n"
        "        return not u.find_spec(m)\n"
        "    except Exception:\n"
        "        return True\n"
        "print('MISS:'+','.join(m for m in ms if miss(m)))\n"
    ) % (mods,)
    rc, out = run(py, code, timeout=90)
    for line in out.splitlines():
        if line.startswith("MISS:"):
            return [x for x in line[5:].split(",") if x]
    # 解释器都跑不起来 / 输出被别的报错冲掉 → 全部按缺失处理（保守，宁可多报）
    return mods


def env_usable(py):
    """(状态, 说明)。状态: ok / incomplete / broken / missing（带缓存）"""
    key = str(py).lower()
    if key in _ENV_CACHE:
        return _ENV_CACHE[key]
    res = _env_usable_uncached(py)
    _ENV_CACHE[key] = res
    return res


_ENV_CACHE = {}


def _env_usable_uncached(py):
    p = Path(py)
    if not p.exists():
        return "missing", "文件不存在"
    rc, out = run(py, "print('RUNOK')", timeout=90)
    if rc != 0 or "RUNOK" not in out:
        reason = [l for l in out.strip().splitlines() if l.strip()]
        return "broken", (reason[-1][:120] if reason else "无法运行该 Python")
    miss = missing_modules(py, COMFY_PROBE)
    if miss:
        return "incomplete", "缺少: %s" % ", ".join(miss)
    return "ok", ""


def compute_cap():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=25)
        line = (r.stdout or "").strip().splitlines()
        if r.returncode == 0 and line and line[0][:1].isdigit():
            return line[0].strip()
    except Exception:
        pass
    return ""


def free_gb(path):
    try:
        return shutil.disk_usage(str(path)).free / (1024 ** 3)
    except Exception:
        return None


def read_pointer(f):
    try:
        if Path(f).exists():
            return Path(f).read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        pass
    return ""


def main() -> int:
    global plan_link
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    venv_py = root / ".venv" / "Scripts" / "python.exe"
    rt_py = root / "runtime" / "python.exe"
    core_py = venv_py if venv_py.exists() else rt_py
    cu_dir = root / "plugins" / "ComfyUI"
    cu_req = cu_dir / "requirements.txt"
    cu_ptr = cu_dir / "python-path.txt"
    ai_ptr = root / "ai-python.txt"

    print_head("内容工作室 环境自检 (Environment self-check)",
               "只做检查，不安装任何东西、不启动任何服务")

    # ---------- 0. 路径与磁盘 ----------
    print("\n[0] 安装位置")
    print("     包根目录: %s" % root)
    if len(str(root)) > 150:
        warn("安装路径较长（%d 字符），Windows 默认 260 字符上限可能让解压/安装失败，"
             "建议解压到更短的路径，例如 D:\\ContentStudio" % len(str(root)))
    else:
        ok("路径长度正常（%d 字符）" % len(str(root)))
    free = free_gb(root)
    if free is not None:
        if free < 4:
            warn("所在磁盘剩余空间只有 %.1f GB，安装本地 AI 运行库（约 2.6GB）可能不够" % free)
        else:
            ok("磁盘剩余 %.1f GB" % free)

    # ---------- 1. 包结构 ----------
    print("\n[1] 包完整性")
    need = {
        "start.bat": "启动脚本",
        "panel.ps1": "安装面板（可选）",
        "runtime/python.exe": "内置 Python 运行时（必需）",
        ".venv/Scripts/python.exe": "核心 Python 环境（必需）",
        "backend/main.py": "后端主程序",
        "backend/requirements-core.txt": "核心依赖清单",
        "frontend/dist/index.html": "前端界面",
        "plugins/ComfyUI/main.py": "ComfyUI 插件（可选）",
    }
    for rel, desc in need.items():
        if (root / rel).exists():
            ok("%-32s %s" % (rel, desc))
        elif "可选" in desc:
            warn("%-32s %s 不存在（可选）" % (rel, desc))
        else:
            bad("包结构", "%s 缺失（%s）" % (rel, desc), "重新解压完整包")

    if not core_py.exists():
        print("\n[!] 没有可用的 Python，后面的检查无法继续")
        _write_plan(args.plan)
        return 1

    # 核心环境本身能不能跑（包被搬动后 venv 可能失效）
    core_state, core_why = env_usable(core_py) if core_py == venv_py else ("ok", "")
    if core_state == "broken":
        bad("环境", "包内 .venv 跑不起来（%s）" % core_why,
            "运行 start.bat 会自动修复（它会把 venv 指回包内 runtime）")
    rc, out = run(core_py, "import sys;print('PYVER',sys.version.split()[0])")
    print("\n[2] Python: %s" % next((l.split()[1] for l in out.splitlines() if l.startswith("PYVER")), "?"))
    core_dists = dists_of(core_py)

    # ---------- 3. 核心依赖 ----------
    core_req = root / "backend" / "requirements-core.txt"
    miss = [n for n in missing_dist_names(core_dists, core_req) if n.lower() not in OPTIONAL_DISTS]
    print("\n[3] 核心后端依赖  (清单 %d 项)" % len(reqs_of(core_req)))
    if miss:
        for n in miss:
            bad("依赖", "缺少: %s" % n, "start.bat fix")
        plan_steps.append("core")
    else:
        ok("全部已安装（包内 .venv）")

    # ---------- 4. ComfyUI 运行环境 ----------
    print("\n[4] ComfyUI 运行环境与依赖")
    # 顺序与插件 start-comfyui.bat 保持一致：插件自带环境 → 包内环境 → 指针文件 → PATH
    candidates = [cu_dir / ".venv" / "Scripts" / "python.exe",
                  cu_dir / "venv" / "Scripts" / "python.exe",
                  venv_py, rt_py]
    pointers = []
    for f in (cu_ptr, ai_ptr):
        v = read_pointer(f)
        if v:
            pointers.append((f, Path(v)))
            candidates.append(Path(v))
    try:
        r = subprocess.run(["where", "python"], capture_output=True, text=True, timeout=30)
        candidates += [Path(x.strip()) for x in (r.stdout or "").splitlines() if x.strip()]
    except Exception:
        pass
    seen, order = set(), []
    for c in candidates:
        k = str(c).lower()
        if k not in seen:
            seen.add(k)
            order.append(c)

    # 指针文件先单独体检（用户把环境挪走了 / 删了，这里要明确提示）
    stale_ptrs = []
    for f, p in pointers:
        if not p.exists():
            stale_ptrs.append((f, p, "环境已不存在（可能被移动或删除）"))
        else:
            st, why = env_usable(p)
            if st == "broken":
                stale_ptrs.append((f, p, "环境跑不起来: %s" % why))
            elif st == "incomplete":
                stale_ptrs.append((f, p, "环境缺依赖: %s" % why))

    effective, eff_state, eff_why = None, "none", ""
    for c in order:
        st, why = env_usable(c)
        if st == "ok":
            effective, eff_state, eff_why = c, "ok", ""
            break
        if effective is None and st in ("incomplete", "broken"):
            effective, eff_state, eff_why = c, st, why
    if effective is None:
        effective, eff_state, eff_why = core_py, "none", ""

    if eff_state == "ok":
        if effective == cu_dir / ".venv" / "Scripts" / "python.exe":
            ok("使用插件自带环境: %s" % effective)
        elif effective == venv_py:
            ok("使用包内核心环境: %s" % effective)
        else:
            ok("复用本机已有环境: %s" % effective)
        miss_c = [n for n in missing_dist_names(dists_of(effective), cu_req)
                  if n.lower().replace("-", "_") not in OPTIONAL_DISTS] if cu_req.exists() else []
        if miss_c:
            bad("依赖", "ComfyUI 环境还缺 %d 个包（缺的功能会报错）" % len(miss_c),
                "start.bat fix" if effective in (venv_py, rt_py) else "在复用的环境里手动补装")
            for n in miss_c[:8]:
                print("          - %s" % n)
            if effective in (venv_py, rt_py):
                plan_steps.append("comfy")
        else:
            ok("依赖齐全")
    else:
        if eff_state == "none":
            bad("依赖", "找不到可用的 ComfyUI 运行环境（没有能用的 torch）", "start.bat fix")
        else:
            bad("依赖", "ComfyUI 运行环境不可用: %s（%s）" % (effective, eff_why), "start.bat fix")
        # 插件此时没有可用环境 → 把依赖装进包内环境（插件会优先用包内环境）
        plan_steps.append("ai")
        if cu_req.exists():
            plan_steps.append("comfy")

    # 失效指针的提示 + 修复建议
    for f, p, why in stale_ptrs:
        warn("路径记录已失效: %s" % f)
        print("         记录的环境: %s" % p)
        print("         原因      : %s" % why)
    if stale_ptrs and eff_state == "ok":
        if str(effective) not in (str(venv_py), str(rt_py)):
            plan_link = str(effective)
            print("         >> 已找到可用环境，**不需要重新下载**：把路径写回即可")
            print("            修复方式: 面板【修复环境路径】按钮，或命令行 start.bat fix")
        else:
            print("         >> 包内环境本身可用，插件会自动用它，也可以直接删掉失效的记录文件")
    elif stale_ptrs and eff_state != "ok":
        print("         >> 没有找到可复用的环境；如需保留原环境请把它移回原位置，")
        print("            否则可用 start.bat fix 重新装一份（约 2.6GB）")

    # 复用环境但不是包内环境：插件需要 python-path.txt 才能找到它
    if eff_state == "ok" and str(effective) not in (str(venv_py), str(rt_py)) \
            and not (str(effective) == str(cu_dir / ".venv" / "Scripts" / "python.exe")):
        if not read_pointer(cu_ptr) or read_pointer(cu_ptr) != str(effective):
            if not plan_link:
                plan_link = str(effective)
                print("         >> 这个环境不在包内：面板【修复环境路径】/ start.bat fix 会把它记录给插件")

    # 插件自带 .venv 失效（被移动过）时提示
    pv = cu_dir / ".venv" / "Scripts" / "python.exe"
    if pv.exists() and effective != pv:
        st, why = env_usable(pv)
        if st in ("broken", "incomplete"):
            warn("plugins\\ComfyUI\\.venv 存在但不可用（%s）→ 插件会优先用它，建议删除该文件夹或用 start.bat 修复" % why)

    # SAM 之前写进核心环境的 .pth 链接是否还有效
    try:
        for cand in [root / ".venv" / "Lib" / "site-packages" / "cs_ai_link.pth"]:
            if cand.exists():
                tgt = cand.read_text(encoding="utf-8", errors="replace").strip()
                if tgt and not Path(tgt).is_dir():
                    warn("SAM 曾把核心环境链接到 %s，但该目录已不存在（环境被移动了？）"
                         "→ 重新运行 plugins\\SAM\\install-sam.bat 或删除 %s" % (tgt, cand.name))
    except Exception:
        pass

    # ---------- 5. torch 与显卡 ----------
    print("\n[5] 本地 AI 运行库 (torch)")
    torch_py = effective if eff_state == "ok" else None
    if torch_py:
        rc, out = run(torch_py, "import torch;print('TORCH',torch.__version__,torch.cuda.is_available())")
        line = next((l for l in out.splitlines() if l.startswith("TORCH")), "TORCH ? ?")
        parts = line.split()
        ver, cuda = parts[1], (parts[2] if len(parts) > 2 else "?")
        ok("torch %s | CUDA available: %s" % (ver, cuda))
        print("         位置: %s" % torch_py)
        cc = compute_cap()
        if cc:
            want = "cu13" if int(float(cc)) >= 12 else "cu12"
            if want not in ver and "+cpu" not in ver:
                warn("显卡算力 %s 建议 %s 版 torch，当前 %s（可能跑不动 GPU）" % (cc, want, ver))
            elif "+cpu" in ver:
                warn("当前是 CPU 版 torch，本地出图会很慢（start.bat ai 可换 CUDA 版）")
            else:
                ok("torch 版本与显卡匹配（算力 %s）" % cc)
        if str(torch_py) not in (str(venv_py), str(rt_py)):
            warn("torch 在包内环境之外 —— SAM 抠图需要跑一次 plugins\\SAM\\install-sam.bat"
                 "（它会把路径链接进核心环境，不重复下载）")
    else:
        warn("torch 未安装 —— 本地生图不可用；云端生图不受影响")
        bad("依赖", "缺少 torch（本地生图 / SAM 需要）", "start.bat fix")

    # ---------- 6. SAM ----------
    print("\n[6] SAM 抠图依赖")
    sam_root = root / "plugins" / "SAM"
    if not sam_root.exists():
        warn("没有 plugins/SAM 目录（跳过）")
    else:
        miss_sam = missing_modules(core_py, SAM_MODULES)
        if miss_sam:
            bad("依赖", "缺少模块: %s" % ", ".join(miss_sam), "start.bat fix")
            plan_steps.append("sam")
        else:
            ok("omegaconf / hydra / iopath 都在（核心环境）")
        model = sam_root / "models" / "sam2_hiera_base_plus.pt"
        if model.exists():
            ok("模型在位 %.0f MB" % (model.stat().st_size / 1048576))
        else:
            bad("插件", "SAM 模型缺失: %s" % model, "重新解压完整包")
        if not (sam_root / "sam2-main" / "sam2" / "build_sam.py").exists():
            bad("插件", "sam2 源码缺失或不完整", "重新解压完整包")
        if not glob.glob(str(sam_root / "sam2-main" / "sam2" / "configs" / "**" / "sam2_hiera_b*.yaml"),
                         recursive=True):
            bad("插件", "sam2 模型配置 yaml 缺失（会导致无法实例化模型）", "重新解压完整包")
        if (sam_root / "installed.flag").exists():
            ok("已完成一键安装（installed.flag）")
        else:
            warn("还没跑过 plugins\\SAM\\install-sam.bat（抠图功能尚未启用）")

    # ---------- 7. 其它 ----------
    print("\n[7] 其它运行依赖")
    rc, out = run(core_py, "import imageio_ffmpeg;print('FFMPEG',imageio_ffmpeg.get_ffmpeg_exe())")
    sys_ff = shutil.which("ffmpeg")
    if "FFMPEG" in out:
        ok("imageio-ffmpeg 自带 ffmpeg")
    elif sys_ff:
        ok("系统 ffmpeg: %s" % sys_ff)
    else:
        warn("没有 ffmpeg（视频相关功能不可用，图片功能不受影响）")
    # 第 79 批：外接 CowAgent(9899) 已摘掉，助手改由内置 Agent 内核承担（无需外部服务）
    ok("工作室助手 = 内置 Agent 内核（不依赖 9899 端口）")
    for label, d, probe in (("内容匠 ContentCraft", root / "plugins" / "ContentCraft", "node"),):
        if not d.exists():
            warn("没有 %s 插件" % label)
            continue
        if probe == "venv":
            if (d / ".venv" / "Scripts" / "python.exe").exists():
                st, why = env_usable(d / ".venv" / "Scripts" / "python.exe")
                ok("%s（自带 .venv）" % label) if st != "broken" else warn(
                    "%s 的 .venv 跑不起来（%s）→ 运行 start.bat 会自动修复" % (label, why))
            else:
                warn("%s 缺 .venv，首次启动会联网安装依赖" % label)
        else:
            if (d / "node_modules" / "next").exists():
                ok("%s（node_modules 已随包）" % label)
            else:
                warn("%s 缺 node_modules，首次启动会 npm install" % label)
    node = root / "node" / "node.exe"
    if node.exists():
        ok("内置 Node.js")
    elif shutil.which("node"):
        ok("系统 Node.js")
    else:
        warn("没有 Node.js（内容匠无法启动）")

    # ---------- 8. 模型 ----------
    print("\n[8] 本地模型")
    cu_models = cu_dir / "models"
    if not cu_models.exists():
        warn("没有 plugins/ComfyUI/models（跳过）")
    else:
        for rel, desc in (("upscale_models/4x_NMKD-Superscale-SP_178000_G.pth", "放大模型 4x_NMKD"),
                          ("inpaint/big-lama.pt", "去水印/重绘 big-lama"),
                          ("lama/big-lama.pt", "去水印节点用的 lama 副本"),
                          ("inpaint/fooocus_inpaint_head.pth", "重绘 head")):
            p = cu_models / rel
            if p.exists():
                ok("%-46s %s (%.0f MB)" % (rel, desc, p.stat().st_size / 1048576))
            else:
                warn("%-46s 缺失（%s 不可用）" % (rel, desc))
        ck = [x for x in (cu_models / "checkpoints").glob("*")
              if x.suffix.lower() in (".safetensors", ".ckpt", ".pt")]
        if ck:
            ok("checkpoints 里有 %d 个模型" % len(ck))
        else:
            warn("checkpoints 里还没有生图大模型（文生图/图生图需要）")

    # ---------- 结论 ----------
    uniq = []
    for s in plan_steps:
        if s not in uniq:
            uniq.append(s)
    print("\n" + "=" * 72)
    if not problems:
        print(" 结论: 所有必需项齐全，可以直接启动。")
        if notes:
            print(" 另有 %d 条提示（不影响核心功能）" % len(notes))
    else:
        print(" 结论: 发现 %d 处缺失/问题" % len(problems))
        for cat, m, fix in problems:
            print("   - [%s] %s" % (cat, m))
            if fix:
                print("        修复: %s" % fix)
    if uniq:
        print(" 建议一键补装: start.bat fix   （将补装: %s）" % ",".join(uniq))
    elif plan_link:
        print(" 不需要下载任何东西：只需把环境路径写回（面板【修复环境路径】/ start.bat fix）")
    else:
        print(" 没有需要补装的依赖。")
    print("=" * 72)

    _write_plan(args.plan, uniq)
    return 1 if problems else 0


def _write_plan(path, steps=None):
    global plan_link
    if not path:
        return
    steps = steps or []
    try:
        Path(path).write_text("STEPS=%s\nLINK=%s\nNOTE=%s\n"
                              % (",".join(steps), plan_link, "; ".join(notes[:4])),
                              encoding="utf-8")
    except Exception as e:
        print("  (写计划文件失败: %s)" % e)


if __name__ == "__main__":
    sys.exit(main())
