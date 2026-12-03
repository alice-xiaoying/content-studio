# -*- coding: utf-8 -*-
"""
异形图片组（第 70 批）
=====================

用户看着一张原文长图说：最上面那排房子和树，"重复了五张"，
"这 5 张是可以替换的……它相当于一种图片组件，多图片组件"，
"这是一个大的组件，你得把它合起来去做，这样的话它才能好看一点"。

拆开看，它其实不是"5 张图"，是**一个** 596×558 的版面被切成 5 个图槽：

    ┌ 标签 ┐
    │      │   ╭───────────────┐
    └──────┘  ╱                 │   大图左上被一条扫满全高的大弧切掉，
      ╭────╮ │                  │   小瓣右上整块切掉；两条弧同向、错位，
     ╱      ││                  │   中间流过一道白 —— 五张图才像一整块版面
    │        ││                 │
    └─┬──┬───┘└──────┬──────────┘
      │小│小│        │  横条    │   下排三格：底边齐，横条与大图左边对齐
      └──┴──┘        └─────────┘

所以这一批做的是"**版式**"，不是"图片样式"：给定 2~5 个图槽，
按既定构图把照片摆成一组，每张照片各自有一个不规则轮廓。
一共五种构图（arc / arch / pair_arch / window / strip），
见 `_PAT`；`arc` 是照原文那块一比一反推的。

三条工程红线（和 64 批一致）
--------------------------
1. **只用内联 style**，微信会剥掉 class/<style>。
2. **不用 position:absolute**。叠压靠"负 margin + 文档顺序"：
   后写的块在上一层，压住先写的块，弧形自然就把下面那张"咬"出一个缺口。
3. **不用 clip-path**。公众号编辑器会吞掉它；不规则轮廓一律用
   border-radius 的斜杠写法（`50% 50% 0 0 / 34% 34% 0 0`），
   百分比半径会跟着框一起缩放，窄屏不会变形。

尺寸怎么定
----------
设计宽度 W=596（640 画板 - 两侧 22）。**宽度写 %，高度写 aspect-ratio，
纵向位移写 margin 的 %（百分比 margin 按容器宽度解析）**——
这样整组在手机上按比例一起缩，不会出现"拱门被拉成烟囱"。
"""

from __future__ import annotations

W = 596.0

# ────────────────────────────────────────────────
# 轮廓库
# ────────────────────────────────────────────────
# 全部是百分比半径，框多宽多高都成比例。
SHAPE = {
    "rect":     "3px",
    "soft":     "12px",                              # 轻圆角
    "tab":      "24px 24px 0 0",                    # 上圆下方的"门框"
    "arch":     "50% 50% 0 0 / 34% 34% 0 0",        # 拱门（原文那个半圆顶）
    "arch_low": "50% 50% 0 0 / 22% 22% 0 0",        # 低拱（宽图用，不显尖）
    "arch_hi":  "50% 50% 0 0 / 50% 50% 0 0",        # 正经半圆（宽高 2:1 时是圆顶）
    "d":        "0 50% 50% 0 / 0 50% 50% 0",        # 左直右半圆（"D"）
    "d_rev":    "50% 0 0 50% / 50% 0 0 50%",        # 右直左半圆（"反 D"）
    "pill":     "999px",                            # 胶囊（只给宽大于高的图用）
    "round":    "50%",                              # 正圆/椭圆
    "leaf":     "0 100% 0 100%",                    # 对角叶（左上到右下）
    "leaf_rev": "100% 0 100% 0",                    # 对角叶（反向）
    "quarter":  "0 100% 0 0",                       # 单角大圆
    "ticket":   "0 0 100% 0",                       # 票根（下沿单角圆）
    "stub":     "0 0 34% 0",                        # 票根（钝一点，竖图用）
    "sweep":    "34% 0 0 0 / 100% 0 0 0",           # 左上被大弧切掉（原文大图）
    "petal":    "0 100% 0 0 / 0 100% 0 0",          # 右上整块切掉（原文小瓣）
}

CN = {"rect": "方", "soft": "圆角", "tab": "门框", "arch": "拱", "arch_low": "低拱",
      "arch_hi": "半圆", "d": "半圆边", "d_rev": "反半圆", "pill": "胶囊",
      "round": "圆", "leaf": "叶", "leaf_rev": "反叶", "quarter": "单角圆",
      "ticket": "票根", "stub": "票根", "sweep": "斜切", "petal": "花瓣"}


def shape_css(shape: str, w: float, h: float) -> str:
    """
    轮廓半径。

    ⚠️ 拱顶必须**按宽高比现算**，不能写死百分比：
    50% 50% / 34% 34% 在 368×300 的框里只拱起 102px，看着像隧道不是拱门。
    想要"正圆顶"，竖直半径 = 宽/2 ÷ 高。宽度一变，拱就跟着变圆变扁，
    所以这里按每个槽的实际比例算，窄屏缩放时形状不会走样。
    """
    if shape in ("arch", "arch_low"):
        cap = 50.0 if shape == "arch" else 26.0
        v = min(cap, (w / 2.0) / h * 100.0)
        return f"50% 50% 0 0 / {v:.1f}% {v:.1f}% 0 0"
    return SHAPE.get(shape, SHAPE["rect"])


def _pct(px: float, basis: float = W) -> str:
    """设计像素 → 百分比。basis 是这个槽真正所在的容器宽度（套了白卡时要减掉内边距）。"""
    return f"{px / basis * 100:.3f}%"


def _ratio(w: float, h: float) -> str:
    return f"{w:.1f}/{h:.1f}"


def _d(t: dict):
    from services import wechat_components as WC
    return WC.dd(t)


# ────────────────────────────────────────────────
# 单个图槽
# ────────────────────────────────────────────────

def _ph_shaped(t: dict, w: float, h: float, shape: str, label: str) -> str:
    """
    异形空槽：虚线 + 加号 + "图片 N"。
    半径跟着轮廓走，编辑者一眼就能看出"这里要一张拱形的图"。
    """
    from services import wechat_components as WC
    d = _d(t)
    c = WC.shade(d.c, .05)
    rad = shape_css(shape, w, h)
    small = h < 150
    fs = 10 if small else 12
    return (
        f'<section style="width:100%;aspect-ratio:{_ratio(w, h)};'
        f'box-sizing:border-box;border:1px dashed {WC.rgba(c, .42)};'
        f'background:{d.soft};border-radius:{rad};text-align:center;'
        f'display:flex;flex-direction:column;align-items:center;'
        f'justify-content:center;padding:0 6%;">'
        + ("" if small else WC._ph_icon(c, 22))
        + f'<section style="font-size:{fs}px;color:{c};line-height:1.5;'
          f'letter-spacing:.5px;">{label}</section>'
        + ("" if small else f'<section style="font-size:9px;color:{WC.rgba(c, .6)};'
                            f'letter-spacing:.5px;margin-top:2px;">'
                            f'{CN.get(shape, "")}形</section>')
        + '</section>'
    )


def tile(t: dict, src: str, *, w: float, h: float, shape: str = "rect",
         label: str = "图片", bw: int = 0, fit: str = "cover") -> str:
    """
    一个图槽。w/h 是设计像素，输出用 aspect-ratio 锁比例。
    bw = 白边宽度（叠压时给 3~4px，两张照片之间就有一道"相纸"的缝）。
    """
    rad = shape_css(shape, w, h)
    if not src or _is_ph(src):
        return _ph_shaped(t, w, h, shape, label)
    css = (f"width:100%;display:block;aspect-ratio:{_ratio(w, h)};"
           f"border-radius:{rad};object-fit:{fit};")
    if bw:
        css += f"border:{bw}px solid #FFFFFF;box-sizing:border-box;"
    return f'<img src="{src}" style="{css}"/>'


def _is_ph(src) -> bool:
    from services import wechat_components as WC
    return WC.is_placeholder(str(src or ""))


def _cell(t: dict, src: str, *, w: float, h: float, shape: str = "rect",
          label: str = "", bw: int = 0, left: float = 0, top: float = 0,
          inline: bool = False, valign: str = "top",
          basis: float = W) -> str:
    """
    版面上的一个格子。left/top 是"相对上一格"的位移（设计像素），
    top 给负数就是往上提 —— 叠压全靠它。
    宽度百分比 + inline-block 时用 valign 对齐基线。
    basis = 容器宽度（默认 596；套了白卡传内宽）。
    """
    st = f"width:{_pct(w, basis)};"
    if inline:
        st += f"display:inline-block;vertical-align:{valign};"
    if left:
        st += f"margin-left:{_pct(left, basis)};"
    if top:
        st += f"margin-top:{_pct(top, basis)};"
    return f'<section style="{st}">{tile(t, src, w=w, h=h, shape=shape, label=label, bw=bw)}</section>'


# ────────────────────────────────────────────────
# 说明条（让一整组"收得住"）
# ────────────────────────────────────────────────

def _cap(t: dict, cap: str, meta: str = "", *, color: str = "") -> str:
    from services import wechat_components as WC
    if not cap and not meta:
        return ""
    d = _d(t)
    col = color or d.c
    return (
        f'<section style="display:flex;align-items:center;'
        f'justify-content:space-between;padding:9px 2px 0;">'
        f'<section style="font-size:10px;letter-spacing:1.8px;'
        f'color:{WC._mix(col, d.bg, .30)};">{cap}</section>'
        f'<section style="font-size:9px;letter-spacing:1.2px;'
        f'color:{d.muted};text-align:right;">{meta}</section></section>'
    )


# ────────────────────────────────────────────────
# 五种构图
# ────────────────────────────────────────────────

def _corner(t: dict, txt: str, meta: str, w: float, h: float, mt: float) -> str:
    """
    左上角的"标签块"。原文那里是一块 WINTER 实色标签 + 几行英文，
    它不是装饰，是把"小瓣上面那块白"占住 —— 不占住，整组看着像缺了一张图。

    ⚠️ 高度走 aspect-ratio、上提走百分比 margin：两者都按容器宽度算，
    窄屏整组一起缩；写死 px 的话在手机上就会盖住小瓣。
    """
    from services import wechat_components as WC
    d = _d(t)
    return (
        f'<section style="width:{_pct(w)};aspect-ratio:{w:.0f}/{h:.0f};'
        f'box-sizing:border-box;margin-top:-{_pct(mt)};padding-right:16px;'
        f'overflow:hidden;">'
        f'<section style="display:inline-block;background:{d.c};padding:4px 10px;">'
        f'<section style="font-size:11px;font-weight:700;color:#FFFFFF;'
        f'letter-spacing:2px;line-height:1.5;">{txt}</section></section>'
        + (f'<section style="font-size:9px;color:{d.muted};letter-spacing:1.6px;'
           f'line-height:2;margin-top:8px;">{meta}</section>' if meta else "")
        + '</section>'
    )


def _wall_arc(t: dict, s: list, bw: int, gap: int,
              cap: str = "", meta: str = "") -> str:
    """
    弧线组（原文同款，5 槽）——照 秀米「WINTER」那块反推的：

        大图  348×400，左上角被一条**扫满整个高度的大弧**切掉；
        小瓣  236×324，右上角整块切掉；两个底边对齐，只隔 12px。
        两条弧同向、错位，中间自然流过一道白色 —— 这才像"一整块版面"，
        而不是"五张图摆一起"。左下两小方 + 右下横条补满下半区。

    给了 cap/meta 就把它们做成小瓣上方的标签块（原文 WINTER 的位置）；
    不给就空着 —— 那块白是留给标题的，不是 bug。
    """
    big, petal = 348, 236
    petal_h = 324
    corner_h = 400 - petal_h - 8          # 角标块正好填满小瓣上方那道白
    corner = _corner(t, cap, meta, petal, corner_h, 400) if cap else ""
    top = (
        _cell(t, s[0], w=big, h=400, shape="sweep", label="图片 2",
              left=W - big, bw=bw)
        + corner
        # 底边对齐：有小瓣就先落在角标下面，没有就直接提"自己整个高度"
        + _cell(t, s[1], w=petal, h=petal_h, shape="petal", label="图片 1",
                bw=bw, top=8 if cap else -petal_h)
    )
    # 下排：两小方压在左边（跟小瓣同宽），横条从大图的左边缘起步 ——
    # 这条竖缝对齐大图的边，版面才立得住；高度差 30px 落在顶边（底边齐）。
    bottom = (
        f'<section style="margin-top:{_pct(gap)};font-size:0;">'
        + _cell(t, s[2], w=118, h=150, shape="soft", label="图片 3", bw=bw,
                inline=True, valign="bottom")
        + _cell(t, s[3], w=118, h=150, shape="soft", label="图片 4", bw=bw,
                inline=True, valign="bottom", left=6)
        + _cell(t, s[4], w=big, h=120, shape="soft", label="图片 5", bw=bw,
                inline=True, valign="bottom", left=6)
        + '</section>'
    )
    return top + bottom


def _wall_arch(t: dict, s: list, bw: int, gap: int) -> str:
    """
    拱门组（5 槽，另一种手势：两张图共用一条弧）：
        上排  D 形（274×340） + 拱（368×340，从左 228 起）—— 左图压右图 46px，
              左图是半圆边，直接压进右图的拱——两张共用一条弧，接缝是咬出来的；
        下排  两小方 + 横条，横条从大图左边缘起步，跟 arc 同一条竖缝。
    """
    # 上排：先画拱，再把 D 提上来压住它的左边缘（后写的在上层）
    top = (
        _cell(t, s[0], w=368, h=340, shape="arch", label="图片 2", left=228, bw=bw)
        + _cell(t, s[1], w=274, h=340, shape="d", label="图片 1", bw=bw, top=-340)
    )
    # 下排：三格 inline-block，间距用 margin
    bottom = (
        f'<section style="margin-top:{_pct(gap)};font-size:0;">'
        + _cell(t, s[2], w=118, h=150, shape="soft", label="图片 3", bw=bw,
                inline=True, valign="bottom")
        + _cell(t, s[3], w=118, h=150, shape="soft", label="图片 4", bw=bw,
                inline=True, valign="bottom", left=6)
        + _cell(t, s[4], w=348, h=120, shape="soft", label="图片 5", bw=bw,
                inline=True, valign="bottom", left=6)
        + '</section>'
    )
    return top + bottom


def _wall_pair_arch(t: dict, s: list, bw: int, gap: int) -> str:
    """
    双拱（2 槽）：右宽拱 352×252，左窄拱 236×312，**顶对齐、留 8px 缝**。
    两张都是拱，就别叠了 —— 拱咬拱会把右边那个拱咬成"左边一条直线"。
    高低差 60px 落在底边，正好给下面的图注留出错落。
    """
    left = 236
    return (
        _cell(t, s[0], w=W - left - gap, h=252, shape="arch", label="图片 1",
              left=left + gap, bw=bw)
        + _cell(t, s[1], w=left, h=312, shape="arch", label="图片 2", bw=bw, top=-252)
    )


def _wall_window(t: dict, s: list, bw: int, gap: int) -> str:
    """
    三连拱（3 槽）：像教堂窗。外面套一张白卡 + 1px 细线，
    三个拱贴在卡里，下面一条双行说明 —— 这组才像"一个组件"。
    """
    from services import wechat_components as WC
    d = _d(t)
    inner = (
        f'<section style="font-size:0;">'
        + _cell(t, s[0], w=186, h=232, shape="arch", label="图片 1", bw=bw,
                inline=True, basis=576)
        + _cell(t, s[1], w=186, h=232, shape="arch", label="图片 2", bw=bw,
                inline=True, left=gap, basis=576)
        + _cell(t, s[2], w=186, h=232, shape="arch", label="图片 3", bw=bw,
                inline=True, left=gap, basis=576)
        + '</section>'
    )
    return (
        f'<section style="background:#FFFFFF;border:1px solid '
        f'{WC._mix(d.c, "#FFFFFF", .72)};padding:10px 10px 0;'
        f'box-shadow:0 8px 26px rgba(0,0,0,.07);">'
        f'{inner}'
        f'<section style="text-align:center;padding:11px 0 12px;">'
        f'<section style="font-size:9px;letter-spacing:3px;color:{WC.rgba(d.c, .75)};'
        f'line-height:1.6;">THREE WINDOWS</section>'
        f'<section style="font-size:9px;letter-spacing:1.5px;color:{d.muted};'
        f'line-height:1.7;">三 扇 窗</section></section>'
        f'</section>'
    )


def _wall_strip(t: dict, s: list, bw: int, gap: int) -> str:
    """
    三条错落（3 槽）：门框 / 拱 / 门框，底边对齐、高低差 50~110px，
    像书架上三本不一样高的书 —— 只有中间那本带拱（一个手势，
    三张都换形状反而像三个人各穿各的）。竖构图的三张图最适合这个。
    """
    return (
        f'<section style="font-size:0;">'
        + _cell(t, s[0], w=182, h=252, shape="tab", label="图片 1", bw=bw,
                inline=True, valign="bottom")
        + _cell(t, s[1], w=216, h=330, shape="arch", label="图片 2", bw=bw,
                inline=True, valign="bottom", left=gap)
        + _cell(t, s[2], w=182, h=214, shape="tab", label="图片 3", bw=bw,
                inline=True, valign="bottom", left=gap)
        + '</section>'
    )


_PAT = {
    "arc": (_wall_arc, 5),
    "arch": (_wall_arch, 5),
    "pair_arch": (_wall_pair_arch, 2),
    "window": (_wall_window, 3),
    "strip": (_wall_strip, 3),
}


def wall(t: dict, shots: list, *, pattern: str = "", cap: str = "",
         meta: str = "", bw: int = 0, gap: int = 8, pad: int | None = None) -> str:
    """
    异形图组统一入口。

    pattern：
      arc        5 槽 —— 大斜切 + 小瓣（原文那块，两条同向弧夹一道白）
      arch       5 槽 —— 拱 + 半圆边，弧线互相咬合
      pair_arch  2 槽 —— 窄高拱 + 宽拱，顶对齐
      window     3 槽 —— 三连拱，外面套白卡
      strip      3 槽 —— 门框/拱/票根，底边对齐
    不给 pattern 就按张数选：2→pair_arch，3→window，≥4→arc。

    槽比图多时，多出来的槽留空（虚线异形空位）；
    图比槽多时，这里只吃掉前 N 张，剩下的由 gallery() 分派到九宫格，绝不丢图。
    """
    d = _d(t)
    shots = [u for u in (shots or [])]
    if not shots:
        shots = [""]
    p = (pattern or "").strip()
    if p not in _PAT:
        n = len(shots)
        p = "pair_arch" if n == 2 else ("window" if n == 3 else "arc")
    fn, slots = _PAT[p]
    use = (shots + [""] * slots)[:slots]
    if p == "arc":
        # 弧线组的图注要放进左上角那块白，底部就不再重复一条
        body = fn(t, use, bw, gap, cap, meta)
        tail = _cap(t, "", meta) if meta and not cap else ""
    else:
        body = fn(t, use, bw, gap)
        tail = _cap(t, cap, meta)
    px = d.pad if pad is None else pad
    return f'<section style="padding:14px {px}px 6px;">{body}{tail}</section>'
