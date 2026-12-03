# -*- coding: utf-8 -*-
"""按主体词表批量铺 spec：色板 × 角度 × 风格 三维轮换。

用法:
  python tools/illust_plan.py --cat 秋季 --out data/illust/_spec_autumn.json
  python tools/illust_plan.py --all --variants 2 --out data/illust/_spec_all.json
  python tools/illust_plan.py --subjects maple,acorn --variants 4 --out x.json
"""
import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBJ = os.path.join(ROOT, "data", "illust", "_subjects.json")

ANGLES = [
    "tilted slightly to the left",
    "tilted slightly to the right",
    "hanging almost vertically",
    "rotated about thirty degrees",
    "seen from a gentle three-quarter angle",
]

# 8 种画法。tone=color 保留原色（拼簇、封面用）；tone=mono 单色（分割线、角花用，可随时染主题色）
STYLES = {
    "flat": (("flat matte vector illustration of a single {s}",
              "bold even dark outline, three flat matte solid colours, no gradient, no shading, no shiny spot"), "color"),
    "paper": (("layered paper-cut illustration of a single {s}",
               "four flat paper layers, subtle paper fibre texture, thin soft shadow between layers"), "color"),
    "line": (("minimal line art illustration of a single {s}",
              "one even stroke weight, mostly white space, a single flat accent fill"), "mono"),
    "silhouette": (("single colour silhouette of a {s}",
                    "one flat solid colour shape only, hard clean edges, no shading, no inner detail"), "mono"),
    "doodle": (("hand-drawn marker doodle of a single {s}",
                "wobbly hand-drawn outline in one ink colour, a few flat colour fills"), "color"),
    "pastel": (("soft flat gouache illustration of a single {s}",
                "muted pastel colours, rounded soft shapes, matte surface, no outline"), "color"),
    "woodcut": (("vintage woodcut print of a single {s}",
                 "black ink linework with even cross hatching, single ink colour, no colour fills"), "mono"),
    "geometric": (("minimal geometric illustration of a single {s}",
                   "built from circles, half circles and rectangles, two flat colours, no outline"), "color"),
    # ---- 以下为"知识类"题材（科学/数学/工程/学术）准备的画法 ----
    "etching": (("old engraving illustration of a single {s}, as on a nineteenth century plate",
                 "black ink line engraving only, dense parallel hatching, "
                 "no colour, no metal surface, not a photograph, no page edges"), "mono"),
    "schematic": (("ruler-and-compass technical drawing of a single {s}",
                   "thin even ink linework, straight construction lines, a few short tick marks, "
                   "hidden edges left out, no shading, no colour fills, drawn flat on the page, "
                   "no page edges, no paper card"), "mono"),
    "glyph": (("minimal pictogram glyph of a single {s}",
               "reduced to a few bold geometric shapes, solid flat fills, "
               "strong negative space, no outline, two flat colours"), "color"),
    "wire": (("isometric wireframe drawing of a single {s}",
              "thin monoline wireframe, every edge drawn through, no fill, "
              "no shading, one dark ink line only"), "mono"),
    "diagram": (("minimal scientific diagram of a single {s}",
                 "thin ink lines joined by small circular nodes, a couple of concentric rings, "
                 "lots of empty space, one flat accent colour"), "mono"),
}

TAIL = ("single isolated object, centred with generous empty margin, "
        "pure white background, nothing behind the object, "
        "crisp clean vector edges, "
        "strictly flat 2D graphic, flat matte colour fills only, "
        "no 3D bevel, no glossy highlight, no specular reflection, no cast shadow, "
        "no gradient mesh, no photorealism, no paper texture background, "
        "no text, no letters, no numerals, no labels or axis ticks with numbers, "
        "no watermark, no frame, no border")


def _seed(sid, v):
    import hashlib
    h = hashlib.md5(f"{sid}::{v}".encode()).hexdigest()
    return int(h[:8], 16) % 10 ** 9


_LIGHT = ("white", "cream", "ivory", "oat", "linen", "sand", "pale", "rice paper", "blush")


def _pick_ink(palette):
    """从色板里挑一个够深的颜色当单色墨（挑到 cream/oat 会画出看不见的浅线）。"""
    parts = [p.strip() for p in palette.split(",")]
    for p in parts:
        if not any(w in p.lower() for w in _LIGHT):
            return p
    return parts[0]


def build_prompt(en, palette, style, angle):
    (head, body), tone = STYLES[style]
    if tone == "mono":
        # 单色系不能再给整套色板，否则模型会照色板上色
        if style == "woodcut":
            colour = "printed in single black ink, no colour fills"
        elif style == "silhouette":
            colour = f"filled with one flat {_pick_ink(palette)} colour only, no second colour"
        else:
            colour = "drawn with one dark ink line, no colour fills"
        return f"{head.format(s=en)}, {colour}, {body}, {angle}, {TAIL}"
    return f"{head.format(s=en)}, {palette}, {body}, {angle}, {TAIL}"


def _sid_off(sid):
    """主体自己的偏移：让同组内不同主体也换画法，不然整组只有三种。"""
    import hashlib
    return int(hashlib.md5(sid.encode()).hexdigest()[:2], 16)


def _cat_off(cat):
    """每个题材给不同起点，避免所有题材都从 flat 起手。"""
    import hashlib
    return int(hashlib.md5(cat.encode()).hexdigest()[:2], 16)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cat", default="", help="题材，可用逗号分隔多个")
    p.add_argument("--all", action="store_true")
    p.add_argument("--subjects", default="")
    p.add_argument("--variants", type=int, default=0, help="覆盖每个主体的变体数")
    p.add_argument("--styles", default="flat,flat,paper,line,doodle,pastel,pastel,geometric,silhouette,woodcut")
    p.add_argument("--w", type=int, default=768)
    p.add_argument("--h", type=int, default=768)
    p.add_argument("--out", required=True)
    a = p.parse_args()

    data = json.load(open(SUBJ, encoding="utf-8"))
    want_sub = {s.strip() for s in a.subjects.split(",") if s.strip()}
    styles = [s.strip() for s in a.styles.split(",") if s.strip()]
    cats = {c.strip() for c in a.cat.split(",") if c.strip()}

    spec = []
    for g in data["groups"]:
        if not a.all and cats and g["cat"] not in cats:
            continue
        palettes = g["palettes"]
        off = _cat_off(g["cat"])
        # 组可以自定画法轮换表：知识类题材（天文/数理）不能跟生活类用同一套
        gstyles = [s.strip() for s in g.get("styles", []) if s.strip()] or styles
        for sid, en, nv in g["subjects"]:
            if want_sub and sid not in want_sub:
                continue
            nv = a.variants or nv
            for v in range(nv):
                style = gstyles[(off + _sid_off(sid) + v * 3) % len(gstyles)]
                pal = palettes[v % len(palettes)]
                ang = ANGLES[v % len(ANGLES)]
                spec.append({
                    "id": f"{g['cat']}/{sid}-{chr(97 + v)}",
                    "kind": "element",
                    "cat": g["cat"],
                    "style": style,
                    "tone": STYLES[style][1],
                    "palette": pal,
                    "w": a.w,
                    "h": a.h,
                    "seed": _seed(sid, v),
                    "prompt": build_prompt(en, pal, style, ang),
                })
    out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
    json.dump(spec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(spec)} items -> {out}")
    for s in spec[:3]:
        print("  ", s["id"], "|", s["prompt"][:110])


if __name__ == "__main__":
    main()
