# -*- coding: utf-8 -*-
"""素材质检：把"不能用的"自动挑出来，避免 1000 张里混进坏图。

判据（针对白底单体，场景图不适用）：
  cut    —— 边缘 3px 内出现非白像素（主体被画布切掉）
  empty  —— 主体占比 < 2%（图位空、只剩一点点）
  fill   —— 主体占比 > 82%（没有留白，缩小时会糊成一块）
  dirty  —— 白底不干净（背景里散落小碎片）

用法: python tools/illust_qc.py [--json out.json]
"""
import glob
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "illust")


def check(path, tol=246, edge=3):
    im = Image.open(path).convert("RGB")
    a = np.array(im)
    minch = a.min(axis=2)
    obj = minch < tol
    h, w = obj.shape
    flags = []

    band = np.concatenate([obj[:edge, :].ravel(), obj[-edge:, :].ravel(),
                           obj[:, :edge].ravel(), obj[:, -edge:].ravel()])
    if band.mean() > 0.004:
        flags.append("cut")

    frac = obj.mean()
    if frac < 0.02:
        flags.append("empty")
    elif frac > 0.82:
        flags.append("fill")

    # 背景碎片：只看"有面积"的孤立块（反锯齿碎点面积多在 1-3px，不算）
    from scipy import ndimage
    lbl, n = ndimage.label(obj)
    if n > 1:
        sizes = ndimage.sum(obj, lbl, range(1, n + 1))
        big = sizes.max()
        stray = int(((sizes >= 40) & (sizes < big * 0.06)).sum())
        if stray:
            flags.append(f"stray{stray}")

    # 风格判据只做参考、不打标（实测 shadow 指标对薄描边/浅色填充误判率过高，
    # 真正区分"扁平 vs 3D"还得靠人眼，或改用硬约束提示词重出）
    core = (minch < 120).astype(np.uint8)
    if core.sum() > 100:
        grown = ndimage.binary_dilation(core, np.ones((9, 9))).astype(bool)
        halo = obj & (~grown)
        shadow = float(halo.sum()) / max(1, int(obj.sum()))
    else:
        shadow = 0.0

    q = (a // 8) * 8
    inside = q[obj]
    ncol = len(np.unique(inside.reshape(-1, 3), axis=0)) if inside.size else 0

    return {"file": os.path.relpath(path, ROOT).replace("\\", "/"),
            "w": w, "h": h, "obj_frac": round(float(frac), 4),
            "shadow": round(shadow, 3), "colors": int(ncol), "flags": flags}


def main():
    kinds = {}
    mp = os.path.join(SRC, "manifest.json")
    if os.path.exists(mp):
        for it in json.load(open(mp, encoding="utf-8")).get("items", []):
            kinds[it["id"].replace("/", "__")] = it.get("kind", "element")

    rows = []
    for f in sorted(glob.glob(os.path.join(SRC, "*.png"))):
        stem = os.path.splitext(os.path.basename(f))[0]
        if stem.startswith("_"):
            continue
        if kinds.get(stem, "element") == "scene":
            continue
        rows.append(check(f))

    bad = [r for r in rows if r["flags"]]
    print(f"{len(rows)} elements, {len(bad)} flagged")
    for r in bad:
        print(f"  {'/'.join(r['file'].split('/')[-1].split('__')):28s} "
              f"{r['obj_frac']:.2f}  {','.join(r['flags'])}")
    out = os.path.join(SRC, "_qc.json")
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", os.path.relpath(out, ROOT))


if __name__ == "__main__":
    main()
