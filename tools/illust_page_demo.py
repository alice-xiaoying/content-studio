# -*- coding: utf-8 -*-
"""把分割线/组件放进一页"真实尺寸"的文章里，检查在 640px 白板下是否好看。

用法: python tools/illust_page_demo.py --cat 秋季 --accent "#B4632F" --out data/illust/_demo_page.png
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

import illust_cluster as C
import illust_component as CP
import illust_rule as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = 640
SS = 2
BG = (251, 247, 240)


def F(sz, bold=False):
    path = r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc"
    return ImageFont.truetype(path, sz * SS)


def wrap(d, text, font, max_w):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cat", default="秋季")
    p.add_argument("--ink", default="#2F2A26")
    p.add_argument("--accent", default="#B4632F")
    p.add_argument("--out", default="data/illust/_demo_page.png")
    p.add_argument("--label", default="秋 日 书")
    p.add_argument("--title", default="风把秋天吹到了窗台上")
    p.add_argument("--body", default="")
    p.add_argument("--key", default="没有两片叶子是一样的")
    p.add_argument("--quote", default="秋天的好，是可以被一片叶子说服。")
    a = p.parse_args()

    ink = R._hex(a.ink)
    acc = R._hex(a.accent)
    cw = W * SS
    canvas_h = 1500 * SS
    im = Image.new("RGB", (cw, canvas_h), BG)
    d = ImageDraw.Draw(im)
    pad = 24 * SS
    inner = cw - pad * 2

    y = pad + 10 * SS

    # 栏目标签（代码画的，不含文字的部分）
    tag_f = F(12, True)
    label = a.label
    tw = d.textlength(label, font=tag_f)
    d.rounded_rectangle([pad, y, pad + tw + 26 * SS, y + 30 * SS], 15 * SS,
                        fill=(*acc, 255), outline=None)
    d.text((pad + 13 * SS, y + 6 * SS), label, font=tag_f, fill=(255, 252, 246))
    y += 46 * SS

    # 分割线（素材串）
    rule = R.render("run", 1200, 150, a.ink, a.accent, cat=a.cat, seed=4).resize((inner, int(inner * 150 / 1200)), Image.LANCZOS)
    im.paste(rule, (pad, y), rule)
    y += rule.size[1] + 14 * SS

    # 标题
    tf = F(25, True)
    title = a.title
    for line in wrap(d, title, tf, inner):
        d.text((pad, y), line, font=tf, fill=ink)
        y += 36 * SS
    y += 4 * SS


    bf = F(15)
    body = a.body or ("十月的风一起，窗台上就落了一层薄薄的金色。先是几片枫叶，后来是银杏，"
                      "叶脉清晰得像谁在纸上描过一遍。我把它们按颜色深浅排开，才发现同一棵树上的叶子，"
                      "竟然没有两片是一样的。")
    for line in wrap(d, body, bf, inner):
        d.text((pad, y), line, font=bf, fill=(ink[0], ink[1], ink[2]))
        y += 27 * SS

    y += 10 * SS

    # 荧光笔 + 一行重点
    hf = F(15, True)
    key = a.key
    kw = d.textlength(key, font=hf)
    hl = CP.render("highlight", color=a.ink, accent=a.accent, w=900, h=90)
    hl = hl.resize((int(kw / SS * SS * 1.06) + 16 * SS, 26 * SS), Image.LANCZOS)
    im.paste(hl, (pad - 6 * SS, y + 3 * SS), hl)
    d.text((pad, y), key, font=hf, fill=ink)
    y += 40 * SS

    # 元素簇（真人眼的"一堆枫叶"）
    cl = Image.new("RGBA", (inner, 210 * SS), (0, 0, 0, 0))
    files = R._pick_distinct(a.cat, 6, seed=11)
    sprites = [Image.open(f).convert("RGBA") for f in files] or []
    if sprites:
        cl = C.place(cl, sprites, seed=12, n=9, mode="band",
                     anchor_scale=(0.22, 0.30), small_scale=(0.12, 0.19))
        im.paste(cl, (pad, y), cl)
        y += cl.size[1] + 6 * SS

    # 分割线（纯代码）
    for st in ("dots", "sprig"):
        rr = R.render(st, 1200, 150, a.ink, a.accent, cat=a.cat).resize((inner, int(inner * 150 / 1200)), Image.LANCZOS)
        im.paste(rr, (pad, y), rr)
        y += rr.size[1] + 8 * SS

    # 引用块（边框组件）
    fr = CP.render("frame", color=a.ink, accent=a.accent, w=900, h=220)
    fw = inner
    fr = fr.resize((fw, int(fw * 150 / 900)), Image.LANCZOS)
    im.paste(fr, (pad, y), fr)
    q = CP.render("quote", color=a.ink, accent=a.accent, w=260, h=220)
    q = q.resize((150, int(150 * 220 / 260)), Image.LANCZOS)
    q.putalpha(q.getchannel("A").point(lambda v: int(v * 0.26)))
    im.paste(q, (pad + 4 * SS, y + 4 * SS), q)
    qf = F(14)
    for i, line in enumerate(wrap(d, a.quote, qf, inner - 40 * SS)):
        d.text((pad + 44 * SS, y + 34 * SS + i * 26 * SS), line, font=qf, fill=(*acc, 255))
    y += fr.size[1] + 16 * SS

    # 收尾
    end = R.render("hair", 1200, 150, a.ink, a.accent).resize((inner, int(inner * 150 / 1200)), Image.LANCZOS)
    im.paste(end, (pad, y), end)

    out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
    im.crop((0, 0, cw, min(canvas_h, y + 60 * SS))).resize(
        (W, min(canvas_h, y + 60 * SS) // SS), Image.LANCZOS).save(out, quality=95)
    print("wrote", out)


if __name__ == "__main__":
    main()
