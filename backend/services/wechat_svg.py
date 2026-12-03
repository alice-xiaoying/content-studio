# -*- coding: utf-8 -*-
"""SVG 轮播（第 71 批）—— 看着是一张图，其实在循环播放

为什么必须是 SVG
----------------
公众号会静默剥掉 `<style>`、`@keyframes`、内联 `animation`（见 wechat_sanitize），
所以 CSS 轮播发出去就是"永远停在第一帧"。唯一活得下来的是 SVG 自带的 SMIL：

    <animate>          → 改透明度（渐变轮播）
    <animateTransform> → 改位移（左右轮播）

清洗器里写着"SMIL 不动"，这条通道是现成的。

三档形态
--------
    slide + dir=left   向左（下一张从右边进来）—— 最像 PPT
    slide + dir=right  向右（下一张从左边进来）
    fade               原地渐变，叠化

三条不会翻车的约束
------------------
1. **不用 clipPath / mask**：它们靠 `id` 引用，而微信保存时会删掉所有 id
   （sanitize 里也照删），一删就整块消失。SVG 根节点**天然裁剪**到 viewBox，
   位移超出的部分自动看不见，根本不需要 clipPath。
2. **不用 <style>**：`stroke-dasharray` 之类全部写成属性。
3. **优雅降级**：SMIL 万一被剥，第一张停在原位、其余 opacity:0 ——
   读者看到的是"一张正常的图"，不是空白，也不是半张。
"""
import html as _html

from services import wechat_components as WC
from services import wechat_frame as WF
from services import wechat_mag as M

W = 640                     # 设计宽度（与画板一致）
_RATIO = {"1:1": (1, 1), "4:3": (4, 3), "3:2": (3, 2), "16:9": (16, 9),
          "3:4": (3, 4), "2:3": (2, 3), "5:4": (5, 4), "21:9": (21, 9)}


def _wh(ratio: str, h: int = 0) -> tuple[int, int]:
    rw, rh = _RATIO.get((ratio or "").strip(), (4, 3))
    if h:
        return W, int(h)
    return W, int(round(W * rh / rw))


def _esc(s: str) -> str:
    return _html.escape(str(s or ""), quote=True)


def _n(x: float) -> str:
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return s or "0"


def _ph(w: int, h: int, txt: str) -> str:
    """SVG 里的空位：虚线框 + 加号 + 文案。和 HTML 空位同一套语言。"""
    return (
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="#F6F4EF" '
        f'stroke="#CFC7B7" stroke-width="1" stroke-dasharray="7 6"/>'
        f'<path d="M{w / 2 - 11} {h / 2 - 18} h22 M{w / 2} {h / 2 - 29} v22" '
        f'stroke="#BEB5A3" stroke-width="1.6" fill="none"/>'
        f'<text x="{w / 2}" y="{h / 2 + 20}" text-anchor="middle" font-size="14" '
        f'fill="#9A9182">{_esc(txt)}</text>'
    )


def _cell(t: dict, src, x: int, y: int, w: int, h: int, *, fit: str,
          label: str) -> str:
    """
    一个满格图位。底下垫一块同色薄底：万一图没加载出来（图床、外链被拦），
    位置还在，不会塌成白洞。
    """
    d = M._d(t)
    base = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
            f'fill="{M.mix(d["c"], "#FFFFFF", .93)}"/>')
    if WC.is_placeholder(src):
        return base + _ph(w, h, label)
    par = "xMidYMid slice" if fit != "contain" else "xMidYMid meet"
    return (base + f'<image x="{x}" y="{y}" width="{w}" height="{h}" '
                   f'preserveAspectRatio="{par}" href="{_esc(src)}"/>')


# ────────────────────────────────────────────────
# 主入口
# ────────────────────────────────────────────────

def carousel(t: dict, imgs, *, mode: str = "slide", dir: str = "left",
             ratio: str = "4:3", dur: float = 4.0, frame: str = "hair",
             fit: str = "cover", dots: bool = True, cap: str = "",
             meta: str = "", label: str = "此处插入图片", h: int = 0,
             pad: int | None = None) -> str:
    """
    imgs 少于 2 张就退化成一张普通图 —— 一张图的"轮播"是自欺欺人。
    dur 是**每张停留的秒数**（含切换），不是总时长。
    """
    pics = [u for u in (imgs or [])]
    if len(pics) < 2:
        if not pics:
            return ""
        return WF.frame(t, pics[0], kind=frame, ratio=ratio, h=h,
                        caption=cap, meta=meta, label=label, pad=pad)

    w, hh = _wh(ratio, h)
    n = len(pics)
    step = max(1.2, float(dur))
    # 换帧只占 12%：停留够久才看清，切换够快才不糊
    move = min(0.50, step * 0.15)
    total = step * n

    cells = [_cell(t, u, 0, 0, w, hh, fit=fit, label=f"{label} {i + 1}")
             for i, u in enumerate(pics)]

    if mode == "fade":
        svg = _fade(t, cells, w, hh, n, step, move, total, dots)
    else:
        svg = _slide(t, cells, w, hh, n, step, move, total, dots, dir)

    body = WF.wrap(t, svg, kind=frame)
    out = f'<section style="padding:10px {M._d(t)["pad"] if pad is None else pad}px 0;' \
          f'font-size:0;">{body}</section>'
    if cap or meta:
        out += WF.cap(t, cap, meta=meta, pad=pad)
    return out


def _slide(t, cells, w, h, n, step, move, total, dots, dir) -> str:
    """左右轮播：整条带子平移，末尾补一张首图，循环时无缝。"""
    seq = cells + [cells[0]] if dir != "right" else [cells[0]] + cells[::-1]
    # 每一格必须自己带位移：`_cell` 里坐标都是 0,0，靠 g 的 translate 排成一条带子
    strip = [f'<g transform="translate({i * w} 0)">{c}</g>' for i, c in enumerate(seq)]

    def x(k):
        return -k * w if dir != "right" else -(n - k) * w

    kt, vs = [0.0], [x(0)]
    for k in range(n):
        kt.append((k * step + step - move) / total)
        vs.append(x(k))
        kt.append((k * step + step) / total)
        vs.append(x(k + 1))

    values = ";".join(f"{_n(v)} 0" for v in vs)
    keys = ";".join(_n(v) for v in kt)
    g = (f'<g><animateTransform attributeName="transform" attributeType="XML" '
         f'type="translate" values="{values}" keyTimes="{keys}" '
         f'dur="{_n(total)}s" repeatCount="indefinite"/>{"".join(strip)}</g>')
    return _svg(w, h, g + (_dots(t, w, h, n, step, move, total) if dots else ""))


def _fade(t, cells, w, h, n, step, move, total, dots) -> str:
    """渐变轮播：全部叠在同一位置，靠 opacity 交叉淡入淡出。"""
    groups = []
    for i, cell in enumerate(cells):
        begin = f' begin="-{_n(i * step)}s"' if i else ""
        groups.append(
            f'<g opacity="0">{cell}'
            f'<animate attributeName="opacity" values="1;1;0;0;1" '
            f'keyTimes="0;{_n((step - move) / total)};{_n(step / total)};'
            f'{_n((total - move) / total)};1" dur="{_n(total)}s"{begin} '
            f'repeatCount="indefinite"/></g>')
    # 首图必须一开始就可见：给它的动画从 0 相位起跑（上面已保证）
    return _svg(w, h, "".join(groups) +
                (_dots(t, w, h, n, step, move, total) if dots else ""))


def _dots(t, w, h, n, step, move, total) -> str:
    """进度点：右上角一枚半透明胶囊，白点跟随当前帧。"""
    r, gap = 3, 9
    pill_w = n * gap + 10
    x0 = w - 14 - pill_w
    y0 = h - 20
    out = [f'<rect x="{x0}" y="{y0}" width="{pill_w}" height="13" rx="6" '
           f'fill="#000000" opacity="0.28"/>']
    for i in range(n):
        cx = x0 + 5 + r + i * gap
        begin = f' begin="-{_n(i * step)}s"' if i else ""
        out.append(
            f'<circle cx="{_n(cx)}" cy="{y0 + 6.5}" r="{r}" fill="#FFFFFF" opacity="0.35">'
            f'<animate attributeName="opacity" values="1;1;0.35;0.35" '
            f'keyTimes="0;{_n((step - move) / total)};{_n(step / total)};1" '
            f'dur="{_n(total)}s"{begin} repeatCount="indefinite"/></circle>')
    return "".join(out)


def _svg(w: int, h: int, inner: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{w}" height="{h}" '
            f'style="display:block;width:100%;height:auto;">{inner}</svg>')
