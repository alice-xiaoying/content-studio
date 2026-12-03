# -*- coding: utf-8 -*-
"""微信公众号兼容清洗器（第 55 批 C1）

为什么要它：微信草稿箱会在保存时**静默剥掉** `<style>`、`@keyframes`、`id`、`script`，
以及白名单外的属性。结果是用户在自己浏览器里看着有动画，发出去变成"停在第一帧全透明"的假死。
与其让平台偷偷剥，不如我们主动降级，并把降级原因写清楚。

原则：
1. **保留终态**：剥掉 `animation` 的同时，若元素带 `opacity:0`（动画的起始态），
   就把透明度摆正到 1 —— 否则剥完动画，内容直接看不见。
2. **只剥"确定会被微信吃掉"的东西**：style/script/id/xlink:href/position:absolute。
   样式本身（内联）保留，只是不再有动画。
3. **SMIL 不动**：`<animate>` / `<animateTransform>` / `<set>` 是微信唯一支持的动画形态，
   原样保留并计数（这就是 V5 的分子）。
4. 输出**人话报告**：哪类东西被降级、为什么、还剩几个动画能播。
"""
import re

_STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.I | re.S)
_SCRIPT_BLOCK = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.I | re.S)
_LINK_STYLE = re.compile(r"<link\b[^>]*rel=\"stylesheet\"[^>]*>", re.I)
_ID_ATTR = re.compile(r"\s+id=\"[^\"]*\"", re.I)
_CLASS_ATTR = re.compile(r"\s+class=\"[^\"]*\"", re.I)
_XLINK = re.compile(r"xlink:href=", re.I)
_ANIM_DECL = re.compile(r"(?:^|;)\s*(?:-webkit-)?animation(?:-[a-z]+)?\s*:[^;]*", re.I)
_TRANS_DECL = re.compile(r"(?:^|;)\s*(?:-webkit-)?transition(?:-[a-z]+)?\s*:[^;]*", re.I)
_STYLE_ATTR = re.compile(r'style="([^"]*)"', re.I)
_OPACITY_ZERO = re.compile(r"opacity\s*:\s*0(?:\.0*)?\s*(?:;|$)", re.I)
_ABS = re.compile(r"position\s*:\s*absolute", re.I)
_SMIL_TAG = re.compile(r"<(animate|animateTransform|set|animateMotion)\b", re.I)
_KEYFRAMES = re.compile(r"@(?:-webkit-)?keyframes", re.I)


def count_smil(html: str) -> int:
    """还能播的动画节点数（微信只认 SMIL）"""
    return len(_SMIL_TAG.findall(html or ""))


def sanitize(html: str) -> dict:
    """返回 {html, report}

    report = {
      stripped: [{kind, count, reason}],
      downgraded: [{kind, count, reason}],
      anim_alive: int,      # 清洗后仍存活的 SMIL 节点数
      size_kb: float,
      notes: [str],
    }
    """
    src = str(html or "")
    out = src
    stripped, downgraded, notes = [], [], []

    # 1) <style> / <link stylesheet> / <script>
    styles = _STYLE_BLOCK.findall(out)
    if styles:
        n_kf = sum(1 for s in styles if _KEYFRAMES.search(s))
        out = _STYLE_BLOCK.sub("", out)
        stripped.append({"kind": "style", "count": len(styles),
                         "reason": f"微信会整段丢弃 <style>（其中 {n_kf} 段含 @keyframes 动画）"})
        if n_kf:
            downgraded.append({"kind": "css-animation", "count": n_kf,
                               "reason": "CSS 动画微信不支持，已剥掉；静态样式已内联保留（若原本停在透明帧已修正为可见）"})
    if _LINK_STYLE.search(out):
        n = len(_LINK_STYLE.findall(out))
        out = _LINK_STYLE.sub("", out)
        stripped.append({"kind": "link-style", "count": n, "reason": "外链样式表微信不加载"})
    if _SCRIPT_BLOCK.search(out):
        n = len(_SCRIPT_BLOCK.findall(out))
        out = _SCRIPT_BLOCK.sub("", out)
        stripped.append({"kind": "script", "count": n, "reason": "微信禁止脚本，动画必须用 SMIL"})

    # 2) id / class（微信会删 id；class 没有 style 表也就没意义，一并清掉减少歧义）
    n_id = len(_ID_ATTR.findall(out))
    if n_id:
        out = _ID_ATTR.sub("", out)
        stripped.append({"kind": "id", "count": n_id, "reason": "微信保存时会删除全部 id（SMIL 的 begin=id.click 因此失效）"})
    n_cls = len(_CLASS_ATTR.findall(out))
    if n_cls:
        out = _CLASS_ATTR.sub("", out)
        stripped.append({"kind": "class", "count": n_cls, "reason": "class 依赖 <style>，样式表已剥，class 无从生效"})

    # 3) xlink:href → href（微信只认 href）
    n_x = len(_XLINK.findall(out))
    if n_x:
        out = _XLINK.sub("href=", out)
        downgraded.append({"kind": "xlink", "count": n_x, "reason": "xlink:href 微信不解析，已改写为 href"})

    # 4) 内联 animation / transition：剥掉，并把"停在透明帧"的元素摆正
    n_anim = 0

    def fix_style(m):
        nonlocal n_anim
        body = m.group(1)
        if not (_ANIM_DECL.search(body) or _TRANS_DECL.search(body)):
            return m.group(0)
        n_anim += 1
        new = _ANIM_DECL.sub("", body)
        new = _TRANS_DECL.sub("", new)
        new = re.sub(r";\s*;", ";", new).strip(" ;")
        # 关键：动画起始常是 opacity:0，剥掉动画后若还留 0，内容就"假死"
        if _OPACITY_ZERO.search(new) or re.search(r"(?:^|;)\s*opacity\s*:\s*0", new, re.I):
            new = re.sub(r"opacity\s*:\s*0(?:\.0*)?", "opacity:1", new, flags=re.I)
            notes.append("有元素原本靠动画从透明淡入，已直接摆为可见，避免变成空白")
        return f'style="{new}"'

    out = _STYLE_ATTR.sub(fix_style, out)
    if n_anim:
        downgraded.append({"kind": "inline-animation", "count": n_anim,
                           "reason": "内联 animation/transition 微信不执行，已移除并保留静态终态"})

    # 5) position:absolute 警示（微信正文里会错位）
    n_abs = len(_ABS.findall(out))
    if n_abs:
        notes.append(f"仍有 {n_abs} 处 position:absolute：微信里容易错位，必要时改成 SVG 的 x/y 定位")

    # 6) 体积（微信正文上限 1MB）
    size_kb = round(len(out.encode("utf-8")) / 1024, 1)
    if size_kb > 1024:
        notes.append(f"正文 {size_kb}KB 超过微信 1MB 上限，需要拆篇或压缩图片")

    alive = count_smil(out)
    if alive:
        notes.append(f"保留 {alive} 个 SMIL 动画节点（微信支持，点击/时间触发均可）")
    elif _KEYFRAMES.search(src) or n_anim:
        notes.append("这篇里的动画全部是 CSS 实现，微信里不会动 —— 需要可播动画请用积木板的 SVG 动画块")

    return {
        "html": out,
        "report": {
            "stripped": stripped,
            "downgraded": downgraded,
            "anim_alive": alive,
            "size_kb": size_kb,
            "notes": notes,
        },
    }
