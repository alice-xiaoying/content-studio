# -*- coding: utf-8 -*-
"""自升级流水线（第 82 批）—— 让"Agent 自己改自己"有刹车。

## 为什么不能直接改源码

让 Agent 直接 `write_file` 覆盖 `backend/...` 或 `frontend/src/...`，只要写错一个
缩进、漏一个 import，**下次启动就整个工作室起不来** —— 用户还得手动去修，
这和"升级"的目的正好相反（OpenClaw / DSH 都在这上面翻过车）。

所以升级必须走四道闸：

```
begin → write(暂存) → validate(编译+构建) → apply(备份后落盘 + 挂 PENDING)
                                                  ↓
                                     下次启动 boot_check()：
                                       起得来 → confirm，升级确认
                                       起不来 → 下一次启动自动 rollback
```

## 目录

- 暂存：`data/upgrades/stage/`（meta.json + files/ 镜像相对路径）
- 快照：`data/upgrades/snap-<id>/`（manifest.json + 被覆盖文件的原件）
- 哨兵：`data/upgrades/pending.json`（state=booting/ok, boots=N）

## 能改哪里

只允许 `backend/`、`frontend/src/`、`VERSION.txt`。`data/`、`.venv/`、
`node_modules/`、`dist/` 不许直接写（dist 只能由构建产物复制）。
"""
from __future__ import annotations

import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import time

from config import DATA_DIR
from version import APP_VERSION

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UP_ROOT = os.path.join(str(DATA_DIR), "upgrades")
STAGE = os.path.join(UP_ROOT, "stage")
PENDING = os.path.join(UP_ROOT, "pending.json")
ALLOW_PREFIX = ("backend/", "frontend/src/")
ALLOW_FILES = ("VERSION.txt",)
MAX_FILE_BYTES = 600 * 1024
KEEP_SNAPSHOTS = 5


def _now() -> float:
    return time.time()


def _jid() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def _write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read_json(path: str, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _safe_rel(path: str) -> tuple[str, str]:
    """把模型给的路径收成仓库相对路径（正斜杠），越界直接拒。"""
    p = str(path or "").strip().replace("\\", "/").lstrip("/")
    if not p:
        return "", "路径为空"
    # 允许传绝对路径，但必须在仓库内
    abs_p = os.path.realpath(os.path.join(REPO, p)) if not os.path.isabs(p) else os.path.realpath(p)
    if not abs_p.startswith(os.path.realpath(REPO) + os.sep):
        return "", f"只能改工作室自己的文件，不能改：{path}"
    rel = os.path.relpath(abs_p, os.path.realpath(REPO)).replace("\\", "/")
    if ".." in rel.split("/"):
        return "", "路径不合法"
    if not (rel.startswith(ALLOW_PREFIX) or rel in ALLOW_FILES):
        return "", (f"这个位置不允许升级改写：{rel}\n"
                    f"只允许 backend/、frontend/src/、VERSION.txt")
    return rel, ""


def _stage_meta() -> dict:
    return _read_json(os.path.join(STAGE, "meta.json"), {}) or {}


def _stage_file(rel: str) -> str:
    return os.path.join(STAGE, "files", rel.replace("/", os.sep))


def begin(label: str = "") -> dict:
    """开一次升级：清掉旧暂存，写 meta。"""
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(os.path.join(STAGE, "files"), exist_ok=True)
    meta = {"id": _jid(), "label": (label or "未命名升级")[:120],
            "ts": _now(), "files": {}, "validated": None, "dist": ""}
    _write_json(os.path.join(STAGE, "meta.json"), meta)
    return {"ok": True, "id": meta["id"], "stage": STAGE,
            "version": APP_VERSION,
            "next": "用 upgrade_write 把改动写进暂存，然后 upgrade_validate"}


def put(path: str, content: str) -> dict:
    """写一个文件到暂存区（不碰线上）。"""
    rel, err = _safe_rel(path)
    if err:
        return {"ok": False, "error": err}
    meta = _stage_meta()
    if not meta:
        return {"ok": False, "error": "还没开始升级，先调 upgrade_begin"}
    data = content if isinstance(content, str) else str(content or "")
    if len(data.encode("utf-8")) > MAX_FILE_BYTES:
        return {"ok": False,
                "error": f"单文件太大（>{MAX_FILE_BYTES // 1024}KB），升级不适合搬大文件"}
    dst = _stage_file(rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(data)
    meta["files"][rel] = {"bytes": len(data.encode("utf-8")), "sha": _sha(data)}
    meta["validated"] = None          # 改了东西，上次校验作废
    _write_json(os.path.join(STAGE, "meta.json"), meta)
    return {"ok": True, "path": rel, "bytes": meta["files"][rel]["bytes"],
            "files": len(meta["files"])}


def stage_read(path: str) -> dict:
    """读暂存里的文件（给"改一半再改"用）；没有就读线上。"""
    rel, err = _safe_rel(path)
    if err:
        return {"ok": False, "error": err}
    sp = _stage_file(rel)
    lp = os.path.join(REPO, rel.replace("/", os.sep))
    p = sp if os.path.isfile(sp) else lp
    if not os.path.isfile(p):
        return {"ok": False, "error": f"文件不存在：{rel}"}
    try:
        text = open(p, encoding="utf-8", errors="replace").read()
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": True, "path": rel, "from": "stage" if p == sp else "live",
            "chars": len(text), "text": text[:MAX_FILE_BYTES]}


def _stage_hash(meta: dict) -> str:
    parts = [f"{k}:{v.get('sha')}" for k, v in sorted((meta.get("files") or {}).items())]
    return _sha("|".join(parts))


def validate(build: bool = False) -> dict:
    """语法 + 导入 + （可选）前端构建。任何一项失败都不许 apply。"""
    meta = _stage_meta()
    if not meta or not meta.get("files"):
        return {"ok": False, "error": "暂存里还没有文件"}
    errors, checked = [], []
    for rel in meta["files"]:
        src = _stage_file(rel)
        if not os.path.isfile(src):
            errors.append(f"{rel}：暂存文件不见了")
            continue
        if rel.endswith(".py"):
            try:
                py_compile.compile(src, cfile=os.path.join(STAGE, "_check.pyc"),
                                   doraise=True)
                checked.append(rel)
            except py_compile.PyCompileError as e:
                errors.append(f"{rel}：{str(e)[:300]}")
        elif rel.endswith((".js", ".mjs", ".cjs")):
            r = subprocess.run(["node", "--check", src], capture_output=True,
                               text=True, timeout=40)
            if r.returncode != 0:
                errors.append(f"{rel}：{r.stderr.strip()[:300]}")
            else:
                checked.append(rel)
        else:
            checked.append(rel)

    built, build_msg = "", ""
    touched_fe = any(r.startswith("frontend/src/") for r in meta["files"])
    if build and touched_fe and not errors:
        out = f"dist_up_{meta['id'].replace('-', '')}"
        frontend = os.path.join(REPO, "frontend")
        try:
            r = subprocess.run(["npm", "run", "build", "--", "--outDir", out,
                                "--emptyOutDir"],
                               cwd=frontend, capture_output=True, text=True,
                               timeout=420, shell=(os.name == "nt"))
            if r.returncode != 0:
                errors.append("前端构建失败：" + ((r.stderr or r.stdout or "")[-500:]))
            else:
                built = os.path.join(frontend, out)
                build_msg = f"构建产物：{built}"
        except Exception as e:
            errors.append(f"前端构建没跑起来：{type(e).__name__}: {e}")

    ok = not errors
    meta["validated"] = {"ok": ok, "hash": _stage_hash(meta), "ts": _now(),
                        "checked": checked, "errors": errors, "dist": built}
    _write_json(os.path.join(STAGE, "meta.json"), meta)
    return {"ok": ok, "checked": len(checked), "errors": errors,
            "built": bool(built), "dist": built, "build_msg": build_msg,
            "hint": ("校验通过，可以 upgrade_apply" if ok else
                     "先按 errors 修文件，重新 validate；不要带着错误 apply")}


def _snapshot(id_: str, files: list[str], meta: dict) -> str:
    snap = os.path.join(UP_ROOT, f"snap-{id_}")
    os.makedirs(os.path.join(snap, "files"), exist_ok=True)
    manifest = {"id": id_, "ts": _now(), "label": meta.get("label") or "",
                "version": APP_VERSION, "files": {}}
    for rel in files:
        live = os.path.join(REPO, rel.replace("/", os.sep))
        existed = os.path.isfile(live)
        manifest["files"][rel] = {"existed": existed}
        if existed:
            dst = os.path.join(snap, "files", rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(live, dst)
    # 前端索引单独留一份（dist 里哈希资源是新增，不覆盖）
    idx = os.path.join(REPO, "frontend", "dist", "index.html")
    if os.path.isfile(idx):
        os.makedirs(os.path.join(snap, "dist"), exist_ok=True)
        shutil.copy2(idx, os.path.join(snap, "dist", "index.html"))
        manifest["dist_index"] = True
    _write_json(os.path.join(snap, "manifest.json"), manifest)
    return snap


def apply(force: bool = False) -> dict:
    """校验通过后落盘：先快照 → 覆盖 → 挂 PENDING（下次启动验证）。"""
    meta = _stage_meta()
    if not meta or not meta.get("files"):
        return {"ok": False, "error": "暂存里还没有文件"}
    v = meta.get("validated") or {}
    if not force and (not v.get("ok") or v.get("hash") != _stage_hash(meta)):
        return {"ok": False, "error": "还没校验通过（或校验后文件又改过），先 upgrade_validate"}
    files = list(meta["files"].keys())
    snap = _snapshot(meta["id"], files, meta)
    # 先挂哨兵，再覆盖 —— 顺序不能反。
    # 哨兵写在覆盖之后：断电 / 进程被杀在复制途中时，except 不执行、哨兵不在，
    # 磁盘上是半个新版本，而下次启动**不知道该回滚**，只能人工修。
    # 写成 applying：boot_check 看到它就知道"上次没写完"，直接按快照还原。
    _write_json(PENDING, {"id": meta["id"], "ts": _now(), "state": "applying",
                          "boots": 0, "files": files, "snap": snap,
                          "version_before": APP_VERSION})
    try:
        for rel in files:
            src = _stage_file(rel)
            dst = os.path.join(REPO, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".upgrade-tmp"
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        # 前端构建产物：复制到 frontend/dist（index.html 已在快照里）
        dist = v.get("dist") or ""
        if dist and os.path.isdir(dist):
            target = os.path.join(REPO, "frontend", "dist")
            os.makedirs(target, exist_ok=True)
            for name in os.listdir(dist):
                s = os.path.join(dist, name)
                d = os.path.join(target, name)
                if os.path.isdir(s):
                    shutil.copytree(s, d, dirs_exist_ok=True)
                else:
                    shutil.copy2(s, d)
            shutil.rmtree(dist, ignore_errors=True)
    except Exception as e:
        # 落盘途中失败：立刻按快照回滚，别留半个版本；哨兵也一起收掉
        _restore(snap)
        try:
            if os.path.isfile(PENDING):
                os.remove(PENDING)
        except OSError:
            pass
        return {"ok": False, "error": f"写入失败，已按快照还原：{type(e).__name__}: {e}"}

    _write_json(PENDING, {"id": meta["id"], "ts": _now(), "state": "booting",
                          "boots": 0, "files": files, "snap": snap,
                          "version_before": APP_VERSION})
    shutil.rmtree(STAGE, ignore_errors=True)
    return {"ok": True, "id": meta["id"], "files": files, "snapshot": snap,
            "needs_restart": True,
            "next": "重启工作室后：起得来会自动确认；连续起不来会在下一次启动自动回滚"}


def _restore(snap: str) -> list[str]:
    man = _read_json(os.path.join(snap, "manifest.json"), {}) or {}
    done = []
    for rel, info in (man.get("files") or {}).items():
        live = os.path.join(REPO, rel.replace("/", os.sep))
        if info.get("existed"):
            src = os.path.join(snap, "files", rel.replace("/", os.sep))
            if os.path.isfile(src):
                os.makedirs(os.path.dirname(live), exist_ok=True)
                shutil.copy2(src, live)
                done.append(rel)
        else:
            try:
                if os.path.isfile(live):
                    os.remove(live)
                    done.append(rel + "（删除新增文件）")
            except OSError:
                pass
    if man.get("dist_index"):
        src = os.path.join(snap, "dist", "index.html")
        dst = os.path.join(REPO, "frontend", "dist", "index.html")
        if os.path.isfile(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            done.append("frontend/dist/index.html")
    return done


def rollback(id_: str = "") -> dict:
    """回滚到某次快照（默认最近一次 pending / 最新快照）。

    指定了 id 却找不到 → 报错，**不要**悄悄退回"最新快照"：
    用户手输 id 打错一个字符，就会在不知情的情况下回到别的版本。
    """
    pend = _read_json(PENDING, {}) or {}
    snap = pend.get("snap") if (pend and not id_) else ""
    if id_:
        snap = os.path.join(UP_ROOT, f"snap-{id_}")
        if not os.path.isdir(snap):
            return {"ok": False, "error": f"没有这个快照：{id_}"}
    if not snap or not os.path.isdir(snap):
        snaps = sorted([d for d in os.listdir(UP_ROOT) if d.startswith("snap-")],
                       reverse=True) if os.path.isdir(UP_ROOT) else []
        if not snaps:
            return {"ok": False, "error": "没有可回滚的快照"}
        snap = os.path.join(UP_ROOT, snaps[0])
    done = _restore(snap)
    try:
        if os.path.isfile(PENDING):
            os.remove(PENDING)
    except OSError:
        pass
    return {"ok": True, "snapshot": snap, "restored": done,
            "needs_restart": True,
            "note": "代码已还原；正在运行的进程要重启才会用回旧代码"}


def boot_check() -> dict:
    """启动时的哨兵：上一次升级没被确认，就自动回滚。必须在 import 路由之前调。"""
    pend = _read_json(PENDING, None)
    if not pend:
        return {"action": "none"}
    state = str(pend.get("state") or "booting")
    if state == "applying":
        # 上一次停在"正在覆盖文件"上：进程在复制途中没了（断电/被杀）。
        # 这时磁盘上是新旧混着的，必须按快照还原，不能当"正常升级"往下走。
        r = rollback()
        return {"action": "rolled_back", "id": pend.get("id"), "partial": True,
                "restored": r.get("restored") or [], "error": r.get("error")}
    if state == "ok":
        # 上一次已经起来了，升级确认，收哨兵（快照留着方便手动回滚）
        try:
            os.remove(PENDING)
        except OSError:
            pass
        return {"action": "confirmed", "id": pend.get("id")}
    if int(pend.get("boots") or 0) >= 1:
        # 第二次启动还是没确认 → 上次八成没起来，自动回滚
        r = rollback()
        return {"action": "rolled_back", "id": pend.get("id"),
                "restored": r.get("restored") or [], "error": r.get("error")}
    pend["boots"] = int(pend.get("boots") or 0) + 1
    _write_json(PENDING, pend)
    return {"action": "first_boot", "id": pend.get("id")}


def confirm_boot() -> None:
    """应用启动成功后调用：把 PENDING 标成 ok（下次启动就会收掉）。"""
    pend = _read_json(PENDING, None)
    if pend and str(pend.get("state")) == "booting":
        pend["state"] = "ok"
        pend["confirmed"] = _now()
        _write_json(PENDING, pend)


def status() -> dict:
    meta = _stage_meta()
    snaps = []
    if os.path.isdir(UP_ROOT):
        for d in sorted((x for x in os.listdir(UP_ROOT) if x.startswith("snap-")),
                        reverse=True)[:KEEP_SNAPSHOTS]:
            man = _read_json(os.path.join(UP_ROOT, d, "manifest.json"), {}) or {}
            snaps.append({"id": d[5:], "label": man.get("label") or "",
                          "ts": man.get("ts"), "files": len(man.get("files") or {}),
                          "version": man.get("version")})
    pend = _read_json(PENDING, None)
    return {"ok": True, "version": APP_VERSION, "repo": REPO,
            "stage": ({"id": meta.get("id"), "label": meta.get("label"),
                       "files": list((meta.get("files") or {}).keys()),
                       "validated": bool((meta.get("validated") or {}).get("ok"))}
                      if meta else None),
            "pending": ({"id": pend.get("id"), "state": pend.get("state"),
                         "boots": pend.get("boots"), "files": len(pend.get("files") or [])}
                        if pend else None),
            "snapshots": snaps,
            "levels": ["begin", "write", "validate", "apply", "rollback"]}


def prune() -> None:
    """只留最近 N 个快照（apply 之后调，不急）。"""
    if not os.path.isdir(UP_ROOT):
        return
    snaps = sorted((x for x in os.listdir(UP_ROOT) if x.startswith("snap-")), reverse=True)
    for d in snaps[KEEP_SNAPSHOTS:]:
        shutil.rmtree(os.path.join(UP_ROOT, d), ignore_errors=True)
