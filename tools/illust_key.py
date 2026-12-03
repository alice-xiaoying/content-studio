# -*- coding: utf-8 -*-
"""把白底插画抠成透明 PNG（扁平矢量专用）。

做法：
 1. 从画布四边洪水填充出背景（近白且连通）
 2. 蒙版向内收 2px —— 这一圈正是"贴着白底的反锯齿像素"，不收掉会在暗底上留白晕
 3. 把内部实体颜色向外推 2px，补回收边让出的地方（不推就会露出白边）
 4. 边缘轻微羽化，裁到内容外接框

用法: python tools/illust_key.py [--tol 248] [--pad 8] [--only-element]
产物: data/illust/_alpha/<原名>.png
"""
import glob
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "illust")
DST = os.path.join(SRC, "_alpha")


def _push_color(arr, mask, rounds=3):
    """把 mask 内的颜色向外膨胀 rounds 圈，填补收边留下的空隙。"""
    k = np.ones((3, 3), np.uint8)
    col = arr.astype(np.float32).copy()
    cur = mask.copy()
    for _ in range(rounds):
        dil_col = cv2.dilate(col, k)
        dil_mask = cv2.dilate(cur.astype(np.uint8), k).astype(bool)
        take = dil_mask & (~cur)
        col[take] = dil_col[take]
        cur = dil_mask
    return col


def key_one(path, tol=248, pad=8, shrink=2, bg_tol=24):
    im = Image.open(path).convert("RGB")
    arr = np.array(im)
    h, w = arr.shape[:2]

    # 底色不写死"纯白"：取四边中位色当参照。木刻版画常带米色纸底，只认纯白会抠不掉。
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]]).astype(np.int16)
    bg_ref = np.median(border, axis=0)
    if bg_ref.min() >= 200:
        dist = np.abs(arr.astype(np.int16) - bg_ref).max(axis=2)
        cand = (dist <= bg_tol).astype(np.uint8)
    else:
        # 底色本身不亮（画了色底），退回"近白"判据
        cand = (arr.min(axis=2) >= tol).astype(np.uint8)

    filled = cand.copy()
    mask = np.zeros((h + 2, w + 2), np.uint8)
    seeds = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)]
    seeds += [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
    for s in seeds:
        if filled[s[1], s[0]] == 1:
            cv2.floodFill(filled, mask, s, 3)
    bg = filled == 3
    obj = (~bg).astype(np.uint8)

    # 去碎屑：扫描边、纸边、孤立小点，面积占比过小的一律清掉（细线残边就靠这个）
    nlab, lab, st, _ = cv2.connectedComponentsWithStats(obj, 8)
    if nlab > 2:
        areas = st[1:, cv2.CC_STAT_AREA]
        keep_min = max(48, int(areas.sum() * 0.004))
        for i in range(1, nlab):
            if st[i, cv2.CC_STAT_AREA] < keep_min:
                obj[lab == i] = 0

    k = np.ones((3, 3), np.uint8)
    core = cv2.erode(obj, k, iterations=shrink) if shrink else obj
    if core.sum() < 16:  # 细笔画保底：收边太狠就退回 1px
        core = cv2.erode(obj, k, iterations=1)

    col = _push_color(arr, core.astype(bool), rounds=shrink + 1)
    alpha = cv2.GaussianBlur(core.astype(np.float32) * 255.0, (3, 3), 0.7)

    rgba = np.dstack([np.clip(col, 0, 255), np.clip(alpha, 0, 255)]).astype(np.uint8)
    out = Image.fromarray(rgba, "RGBA")

    bbox = out.split()[-1].point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                min(w, bbox[2] + pad), min(h, bbox[3] + pad))
        out = out.crop(bbox)

    os.makedirs(DST, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(DST, name + ".png")
    out.save(dst)
    return dst, out.size


def main():
    tol, shrink, only_el = 248, 2, False
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--tol":
            tol = int(args[i + 1])
        elif a == "--shrink":
            shrink = int(args[i + 1])
        elif a == "--only-element":
            only_el = True

    kinds = {}
    mpath = os.path.join(SRC, "manifest.json")
    if os.path.exists(mpath):
        for it in json.load(open(mpath, encoding="utf-8")).get("items", []):
            kinds[it["id"].replace("/", "__")] = it.get("kind", "element")

    files = [f for f in sorted(glob.glob(os.path.join(SRC, "*.png")))
             if not os.path.basename(f).startswith("_")]
    n = 0
    for f in files:
        stem = os.path.splitext(os.path.basename(f))[0]
        if only_el and kinds.get(stem, "element") != "element":
            continue
        dst, size = key_one(f, tol=tol, shrink=shrink)
        n += 1
        print(f"keyed {stem:34s} -> {size[0]}x{size[1]}")
    print(f"{n} keyed")


if __name__ == "__main__":
    main()
