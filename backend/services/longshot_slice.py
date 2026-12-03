"""
长截图「按结构切」—— 不是按固定高度切。

思路（三层）：
  1. 行墨量剖面：每行先求行内中位色，再看有多少像素偏离它。
     整行都"平"= 空白带（画布、卡片内的留白都算）。
  2. 空白带聚类：同一段落里行间空隙高度几乎恒定（32~37px），
     组件之间的空隙明显更大（46~300px）。用 Otsu 把空隙高度分成两簇，
     小簇当"行距"合并，大簇当"接缝"切。
  3. 连续性守卫：万一切在照片中间，接缝两侧行色几乎相同，
     这种接缝撤销（不给一张照片开刀）。

输出每个视觉单元的 y/h + 特征（填充色、是否有竖边框、是否像照片、文字行数），
供上层判断"这是组件还是用户插的图"。
"""
from __future__ import annotations

import json
import os
from typing import Any

import numpy as np
from PIL import Image


# ────────────────────────────────────────────────
# 剖面
# ────────────────────────────────────────────────

def _profiles(a: np.ndarray) -> dict:
    h, w, _ = a.shape
    m = max(6, int(w * 0.035))
    core = a[:, m:w - m]
    med = np.median(core, axis=1, keepdims=True)
    d = np.abs(core - med).sum(axis=2)
    q88 = np.percentile(d, 88, axis=1)
    return {"med": med[:, 0, :], "q88": q88, "margin": m,
            "mean": core.mean(axis=1)}


def _runs(flag: np.ndarray, min_len: int = 6) -> list[tuple[int, int]]:
    out, s = [], None
    for i, v in enumerate(flag):
        if v and s is None:
            s = i
        elif not v and s is not None:
            out.append((s, i - s))
            s = None
    if s is not None:
        out.append((s, len(flag) - s))
    return [r for r in out if r[1] >= min_len]


def _otsu(vals: list[float]) -> float:
    """一维两簇阈值（值越小越"紧"）。数据少时退回中位数。"""
    v = np.array(sorted(vals), dtype=float)
    if len(v) < 6:
        return float(np.median(v) * 1.4) if len(v) else 40.0
    best, bth = -1, float(np.median(v))
    for i in range(1, len(v)):
        a, b = v[:i], v[i:]
        if len(a) < 2 or len(b) < 2:
            continue
        score = len(a) * len(b) * (b.mean() - a.mean()) ** 2
        if score > best:
            best, bth = score, (v[i - 1] + v[i]) / 2
    return float(bth)


def _same_content(a: np.ndarray, y0: int, y1: int, tol: float = 26.0) -> bool:
    """接缝两侧的行是否是"同一样东西"（切在照片/色块中间的特征）。"""
    up = a[max(0, y0 - 2):y0].mean(axis=(0, 1))
    dn = a[y1:y1 + 2].mean(axis=(0, 1))
    return float(np.abs(up - dn).sum()) < tol


def _frame_continues(a: np.ndarray, y: int, n: int, bg: np.ndarray,
                     tol: float = 46.0) -> bool:
    """
    接缝上下两侧，是否存在**同一条细竖线**在延续。
    必须是"细线"（左右各 7px 是底），照片那种大片墨不算 ——
    否则每张满宽照片都会把接缝挡掉，整篇切不开。
    """
    h, w, _ = a.shape
    if y < 14 or y + n + 14 >= h:
        return False
    up = a[y - 14:y]                     # (14,w,3)
    dn = a[y + n:y + n + 14]
    iu = (np.abs(up - bg).sum(axis=2) > tol).mean(axis=0) > 0.75
    idn = (np.abs(dn - bg).sum(axis=2) > tol).mean(axis=0) > 0.75
    both = iu & idn
    for x in np.where(both)[0]:
        if x < 7 or x > w - 8:
            continue
        # 左右邻列必须是底（细线特征）
        lu = (np.abs(up[:, x - 7]).sum(axis=1) > tol).mean()
        ru = (np.abs(up[:, x + 7]).sum(axis=1) > tol).mean()
        ld = (np.abs(dn[:, x - 7]).sum(axis=1) > tol).mean()
        rd = (np.abs(dn[:, x + 7]).sum(axis=1) > tol).mean()
        if max(lu, ru, ld, rd) < 0.35:
            return True
    return False


def _h_edges(a: np.ndarray, frac: float = 0.86, jump: float = 20.0,
             min_shift: float = 0.0) -> list[int]:
    """
    整行"齐刷刷换色"的位置 = 两个块的分界（照片上沿、卡片上沿）。
    min_shift：两侧平均色至少要差这么多，滤掉照片内部的横向纹理。
    """
    d = np.abs(np.diff(a, axis=0)).max(axis=2)
    strong = (d > jump).mean(axis=1) >= frac
    lum = a.mean(axis=2)
    out = []
    for i in np.where(strong)[0]:
        y = int(i) + 1
        if min_shift and y >= 6 and y + 6 < a.shape[0]:
            up = lum[y - 6:y].mean()
            dn = lum[y:y + 6].mean()
            if abs(dn - up) < min_shift:
                continue
        out.append(y)
    return out


# ────────────────────────────────────────────────
# 单元特征
# ────────────────────────────────────────────────

def _features(a: np.ndarray, y: int, h: int, seam_h: float) -> dict:
    hh, w, _ = a.shape
    blk = a[y:y + h]
    flat = blk.reshape(-1, 3)
    med = np.median(flat, axis=0)

    # 填充色（去掉两端 8% 后的众数，量化到 8 级）
    q = (flat // 8 * 8)
    vals, cnt = np.unique(q, axis=0, return_counts=True)
    fill = vals[cnt.argmax()]

    # 竖边框：左右 6%~18% 区域内是否有整列"明显不同于填充色"
    off = np.abs(blk - fill).sum(axis=2)
    col = (off > 60).mean(axis=0)
    zl, zr = int(w * 0.06), int(w * 0.18)
    border = bool((col[zl:zr] > 0.55).any() or (col[w - zr:w - zl] > 0.55).any())

    # 是否像照片：色彩种类多 + 无明显大片纯色
    sat = (blk.max(axis=2) - blk.min(axis=2))
    hue_n = len(np.unique((sat > 28)))
    colorful = float((sat > 28).mean())
    uniform = float((off < 12).mean())

    # 文字行数：单元内再找一次"安静行"
    d = np.abs(blk - np.median(blk, axis=1, keepdims=True)).sum(axis=2)
    q88 = np.percentile(d, 88, axis=1)
    lines = len([r for r in _runs(q88 > 20, 4) if r[1] <= max(14, seam_h * 1.1)])

    return {
        "y": y, "h": h,
        "fill": "#%02X%02X%02X" % tuple(int(v) for v in fill),
        "border": border,
        "colorful": round(colorful, 3),
        "uniform": round(uniform, 3),
        "text_lines": lines,
        "aspect": round(h / w, 3),
    }


# ────────────────────────────────────────────────
# 主流程
# ────────────────────────────────────────────────

def segment(path: str, *, cut_min: float = 0.0, split_tall: float = 1.7) -> dict:
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    h, w, _ = a.shape
    p = _profiles(a)

    # 每张图的纸纹/渐变不同，"安静"的门槛按自身分布定
    tq = float(np.percentile(p["q88"], 12))
    tq = max(8.0, min(28.0, tq))
    quiet = p["q88"] <= tq
    gaps = _runs(quiet, 6)

    # 画布色：取所有安静行的中位色
    bg_rows = p["med"][quiet]
    bg = (np.median(bg_rows, axis=0) if len(bg_rows) > 8
          else np.median(a[:, :10].reshape(-1, 3), axis=0))

    # 行距与组件间距的绝对值太接近（35 vs 46），全局阈值一定切坏正文。
    # 改用**局部离群**：一个空隙若比左右邻居都明显大，才是接缝；
    # 一串高度相同的空隙是"行距节奏"，不切。
    hs = [n for _, n in gaps]
    cand = []
    for i, (y, n) in enumerate(gaps):
        if n < 24:
            continue
        near = [hs[j] for j in range(max(0, i - 2), min(len(hs), i + 3)) if j != i]
        base = max(near) if near else n
        if n >= 46 or (near and n >= 1.30 * base):
            cand.append((y, n))

    thr = round(float(np.median(hs)) if hs else 32, 1)
    if cut_min:
        cand = [(y, n) for y, n in cand if n >= cut_min]

    # 守卫 ①：切在照片中间（两侧行色接得上）→ 撤销
    # 守卫 ②：框线在接缝两侧都还在延续（卡片内部）→ 撤销
    kept = []
    for y, n in cand:
        if y > 0 and y + n < h:
            if _same_content(a, y, y + n):
                continue
            if _frame_continues(a, y, n, bg):
                continue
        kept.append((y, n))

    units, cur = [], 0
    for y, n in kept:
        if y - cur >= 24:
            units.append([cur, y - cur])
        cur = y + n
    if h - cur >= 24:
        units.append([cur, h - cur])

    # 守卫 ③：比画板宽度还"高"的粗块，说明空隙不够、几块粘在一起，
    #          用"整行换色"的硬边界再细分一次。
    line_h = float(np.median(hs)) if hs else 32.0
    fine = []
    for y, uh in units:
        if uh <= split_tall * w:
            fine.append((y, uh))
            continue
        # 满宽硬边界太严（照片多是内缩的），逐级放宽
        edges: list[int] = []
        for fr, jp, ms in ((0.80, 18, 26), (0.60, 12, 34), (0.45, 10, 44)):
            edges = [e for e in _h_edges(a[y:y + uh], fr, jp, ms)
                     if 60 < e < uh - 60]
            if len(edges) >= 2:
                break
        prev = 0
        for e in edges + [uh]:
            if e - prev >= 40:
                fine.append((y + prev, e - prev))
            prev = e
    units = fine

    out = []
    for y, uh in units:
        f = _features(a, y, uh, line_h)
        f["type"] = guess(f, uh, w, thr)
        out.append(f)

    return {"file": os.path.basename(path), "w": w, "h": h,
            "gap_thr": round(thr, 1), "quiet_thr": round(tq, 1),
            "n_gaps": len(gaps), "bg": "#%02X%02X%02X" % tuple(int(v) for v in bg),
            "units": out}


def guess(f: dict, h: int, w: int, thr: float) -> str:
    """粗分：只用来排序查看，最终由人确认。"""
    ar = h / w
    if ar < 0.05:
        return "分隔/细条"
    if f["text_lines"] >= 2 and f["colorful"] < 0.12 and ar < 0.9:
        return "文字段"
    if f["colorful"] > 0.35 and f["text_lines"] <= 2:
        return "照片"
    if f["border"]:
        return "卡片(带框)"
    if ar > 0.45 and f["colorful"] < 0.3:
        return "色块/标题区"
    return "混合"


def crop_all(path: str, res: dict, outdir: str, pad: int = 6) -> list[str]:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    os.makedirs(outdir, exist_ok=True)
    names = []
    for i, u in enumerate(res["units"]):
        y0 = max(0, u["y"] - pad)
        y1 = min(h, u["y"] + u["h"] + pad)
        n = f"{i:02d}_{u['y']}-{u['y'] + u['h']}_{u['type'].replace('/', '_')}.png"
        im.crop((0, y0, w, y1)).save(os.path.join(outdir, n))
        u["crop"] = n
        names.append(n)
    return names


def montage(path: str, res: dict, out: str, cols: int = 6,
            cell_w: int = 220, label_h: int = 18) -> str:
    """带编号与 y 区间的总览图，便于对着编号说"这块是卡片"。"""
    from PIL import ImageDraw
    im = Image.open(path).convert("RGB")
    w, h = im.size
    cells = []
    for i, u in enumerate(res["units"]):
        c = im.crop((0, u["y"], w, u["y"] + u["h"]))
        sc = cell_w / w
        c = c.resize((cell_w, max(8, int(u["h"] * sc))), Image.LANCZOS)
        cells.append((i, c, u))
    rows = (len(cells) + cols - 1) // cols
    ch = max(c.height for _, c, _ in cells)
    sheet = Image.new("RGB", (cols * (cell_w + 8) + 8,
                              rows * (ch + label_h + 8) + 8), "white")
    dr = ImageDraw.Draw(sheet)
    for k, (i, c, u) in enumerate(cells):
        cx = 8 + (k % cols) * (cell_w + 8)
        cy = 8 + (k // cols) * (ch + label_h + 8)
        sheet.paste(c, (cx, cy + label_h))
        dr.rectangle([cx - 1, cy - 1, cx + cell_w, cy + label_h + c.height],
                     outline="#CCCCCC")
        dr.text((cx + 2, cy + 3), f"#{i} y{u['y']} {u['h']}px",
                fill="#111111")
    sheet.save(out)
    return out
