# -*- coding: utf-8 -*-
"""装配「完整性守恒」闸门（第 53 批 A2）

背景：装配 prompt 里早就写了「不得删减原文」，但它只是提示词 —— 模型慢/小/限流时照样漏段。
用户那次真实运行 430 字进、268 字出（A1 修掉顶层收编之后仍有漏段风险）。
这里把它变成**代码闸门**：

  1. audit()   ：输入文章 vs 输出 HTML 的汉字保留率 + 逐段缺失清单
  2. backfill()：缺失段落用主题配色生成朴素 section 追加回去（AI 负责美，代码负责全）
  3. number_paragraphs()：给 prompt 用的「§N 段落清单」，让模型有显式锚点（方案二）

判据口径（重要，别随意改）：
- 只数 CJK 字符（`\\u4e00-\\u9fff`），剥掉标签/style/script/实体 → 排版加的字不计入分子，
  但会在分母外（分子可能略大于分母，属正常：小标题/装饰文字）。
- 段落判定用 **8 字窗口覆盖率**：AI 允许合并/微调句子，所以单段 ≥60% 窗口命中即算在。
- 段落太短（<12 汉字）不参与判定（"是的。" 这种到处都能命中，测了没意义）。
"""
import html as _html
import re

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_TAG_RE = re.compile(r"<[^>]+>")
_STYLE_BLOCK_RE = re.compile(r"<(style|script)\b[^>]*>.*?</\1\s*>", re.I | re.S)
_WS_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"[^\u4e00-\u9fff]")
_MARKER_RE = re.compile(r"【插图\d+】")
_SECTION_OPEN_RE = re.compile(r"<section\b", re.I)

# 段落判定门槛
MIN_PARA_CJK = 12
WINDOW = 8
PARA_PRESENT_RATIO = 0.6
# 二元组兜底门槛：段落被拆成标签/图表时，8 字窗口认不出但字都还在
BIGRAM_PRESENT_RATIO = 0.80
# 数字命中率门槛：数据型段落被做成图表时，文字顺序会散掉，但数字还在
NUMERIC_PRESENT_RATIO = 0.70
# 数字判据的附加门槛：整段文字至少有一半的字还在（真正没写的一段，二元组会很低）
NUMERIC_MIN_BIGRAM = 0.45
# 整体保留率门槛：低于它才触发回填（高于它说明只是正常改写，不必插手）
RETENTION_GATE = 0.90
# 回填后仍低于它 → 在前端明确告警
RETENTION_WARN = 0.95

SIGNATURE_HINTS = ("关注", "在看", "点赞", "扫码", "二维码", "作者", "编辑", "声明", "END", "完", "来源")


def plain_text(html_or_text):
    """剥标签/样式/脚本 → 纯文本（用于数汉字）"""
    s = str(html_or_text or "")
    s = _STYLE_BLOCK_RE.sub(" ", s)
    s = _TAG_RE.sub(" ", s)
    s = _html.unescape(s)
    return s


def cjk_count(html_or_text):
    return len(CJK_RE.findall(plain_text(html_or_text)))


def _norm(text):
    """只留汉字，用于窗口匹配（标点/空格/数字/英文都不参与，避免被排版差异影响）"""
    return _NON_WORD_RE.sub("", plain_text(text))


def split_paragraphs(article):
    """文章 → 段落列表（保留原始顺序；去掉配图位标记与过短段落）"""
    raw = str(article or "")
    raw = _MARKER_RE.sub("", raw)
    lines = [_WS_RE.sub(" ", ln).strip() for ln in raw.splitlines()]
    # 先按空行分段；没有空行就按行；单行超长（模型一口气输出）再按句号切
    blocks = []
    buf = []
    for ln in lines:
        if not ln:
            if buf:
                blocks.append(" ".join(buf))
                buf = []
            continue
        buf.append(ln)
    if buf:
        blocks.append(" ".join(buf))
    if len(blocks) <= 1:
        text = blocks[0] if blocks else ""
        parts = re.split(r"(?<=[。！？!?])", text)
        blocks = [p.strip() for p in parts if p.strip()]
    out = []
    for b in blocks:
        if cjk_count(b) >= MIN_PARA_CJK:
            out.append(b)
    return out


def _coverage(para_norm, out_norm):
    """段落 8 字窗口在输出里命中的比例"""
    n = len(para_norm)
    if n < WINDOW:
        return 1.0 if para_norm and para_norm in out_norm else 0.0
    total = n - WINDOW + 1
    # 大段落抽样，避免 3000 字时做几万次 in 判断
    step = max(1, total // 60)
    idxs = list(range(0, total, step))
    hit = sum(1 for i in idxs if para_norm[i:i + WINDOW] in out_norm)
    return hit / len(idxs)


def _bigram_rate(para_norm, out_norm, out_grams=None):
    """二元组命中率：段落被拆成多个标签时仍然能认出来。

    ⚠️ 为什么必须有这一层（2026-11-28 实测）：06 数据信息图那篇，AI 把正文
    「纯文字无分段：读完率 22%；有章节标题与小标题：读完率 34%……」直接做成了
    横向柱状图 —— 文字被拆到 4 个柱子标签里，**一件没少**，但 8 字连续窗口
    一个都划不过去 → audit 判成缺失 → backfill 把整段当纯文本粘到文末，
    于是同一批数字在图上出现一次、在文末又出现一次，读者看着像"内容重复"。
    二元组只看"这两字相邻出现过没有"，跨标签也能命中，正好治这种情况。
    """
    n = len(para_norm)
    if n < 2:
        return 1.0
    grams = {para_norm[i:i + 2] for i in range(n - 1)}
    if not grams:
        return 1.0
    if out_grams is None:
        out_grams = {out_norm[i:i + 2] for i in range(len(out_norm) - 1)}
    hit = sum(1 for g in grams if g in out_grams)
    return hit / len(grams)


def _numeric_rate(para, out_text):
    """数字命中率：段落里的关键数字在输出里是否都出现过。

    为什么还要这一层（2026-11-28 实测 06 那篇）：数据型段落被 AI 做成柱状图时，
    文字顺序全被打乱（「纯文字无分段：读完率 22%」→ 柱子标签），二元组只剩 0.50~0.85，
    比阈值 0.80 低一点点就被判成漏段 → 文末粘一份纯文本，读者看到的就是重复。
    但**数字是数据的指纹**：22 / 34 / 47 都在图上，就说明这段数据确实用上了。
    反过来，如果模型整段没写，这些数字一个都不会出现在输出里。
    """
    nums = [n for n in re.findall(r"\d+(?:\.\d+)?", str(para or "")) if len(n.replace(".", "")) >= 1]
    if len(nums) < 2:
        return None            # 数字太少（1 个）偶然命中的概率高，不足以当证据
    hit = sum(1 for n in nums if n in out_text)
    return hit / len(nums)


def dedupe_repeated(html, threshold=0.85, min_shared=8):
    """删掉「同一句话被做了两遍」的冗余块。返回 (新 html, 删掉的段数)。

    ⚠️ 实测（2026-11-28，06 数据信息图那篇）：
    AI 把一段结论**既做成深色卡片底部的结论条，又原样留了一个正文段落**。
    读者看到的就是"这段话说了两遍"。这不是模型漏了什么，是它**两边都想保**。
    提示词说不清（哪一份该留？卡片里的更精致，正文里的更完整），代码可以判。

    判据用「小集合覆盖率」而不是 Jaccard：两段话长短差得多时 Jaccard 会被稀释。
    实测那一对 Jaccard 只有 0.60，但短的那份 88% 的二元组都长的那份里有 ——
    这就是同一句话的两种写法（「反直觉结论：…」vs「反直觉的结论：…原因很简单——…」）。
    保留**前一段**（通常精致版在上），删后一段。

    只处理"平铺顶层块里只有一个 <p> 的段落 section"，绝不动卡片内部结构。
    """
    if not html:
        return html, 0
    pat = re.compile(r'<section\b[^>]*>\s*<p\b[^>]*>([^<]{20,})</p>\s*</section>', re.S)
    blocks = [(m.start(), m.end(), m.group(1)) for m in pat.finditer(html)]
    if len(blocks) < 2:
        return html, 0

    def grams(t):
        n = _norm(t)
        return {n[i:i + 2] for i in range(len(n) - 1)} if len(n) > 2 else set()

    keep = []
    drop = []
    for s, e, text in blocks:
        g = grams(text)
        if not g:
            keep.append((s, e, text, g))
            continue
        dup = False
        for _s2, _e2, _t2, g2 in keep:
            if not g2:
                continue
            shared = len(g & g2)
            cover = shared / min(len(g), len(g2))
            if shared >= min_shared and cover >= threshold:
                dup = True
                break
        if dup:
            drop.append((s, e))
        else:
            keep.append((s, e, text, g))
    if not drop:
        return html, 0
    out = html
    for s, e in sorted(drop, reverse=True):
        out = out[:s] + out[e:]
    return out, len(drop)


def audit(article, html):
    """返回 {before, after, rate, missing:[{index, text, coverage}], paragraphs}

    判「这一段到底进没进成品」用两级口径：
      ① 8 字连续窗口（严格）≥60% → 在
      ② 否则看二元组命中率（宽松，跨标签也认）≥80% → 也算在（内容被拆成图表/卡片标签）
    两级都不达标才算缺失。只有①会把「正文被做成图表」误判成漏段。
    """
    paras = split_paragraphs(article)
    out_norm = _norm(html)
    out_grams = {out_norm[i:i + 2] for i in range(len(out_norm) - 1)} if out_norm else set()
    # 分母也剥掉【插图N】标记：那两个字不是正文，不该算进「应保留字数」
    before = cjk_count(_MARKER_RE.sub("", str(article or "")))
    after = cjk_count(html)
    missing = []
    for i, p in enumerate(paras):
        pn = _norm(p)
        cov = _coverage(pn, out_norm)
        if cov >= PARA_PRESENT_RATIO:
            continue
        bg = _bigram_rate(pn, out_norm, out_grams)
        if bg >= BIGRAM_PRESENT_RATIO:
            continue          # 内容已被拆进标签/图表，不算缺失
        # 数字型段落：关键数字都在 + 文字二元组不算太低 → 数据被做成图表了
        nr = _numeric_rate(p, plain_text(html))
        if nr is not None and nr >= NUMERIC_PRESENT_RATIO and bg >= NUMERIC_MIN_BIGRAM:
            continue
        missing.append({"index": i, "text": p, "coverage": round(cov, 3),
                        "bigram": round(bg, 3), "numeric": None if nr is None else round(nr, 3)})
    rate = (after / before) if before else 1.0
    return {
        "before": before,
        "after": after,
        "rate": round(min(rate, 1.0) if before else 1.0, 4),
        "raw_rate": round(rate, 4),
        "paragraphs": len(paras),
        "missing": missing,
        "missing_count": len(missing),
        "backfilled": 0,
    }


def _esc(text):
    return _html.escape(str(text or ""), quote=False)


def repair_truncated(html):
    """修复被截断的 HTML：砍掉末尾半个标签 + 补齐未闭合的 section

    为什么需要：模型写到一半断掉时（finish_reason=length），后半篇内容根本没输出。
    以前只能提示用户"文章可能不全"；现在先修好骨架，再用原文把缺的段落补齐 ——
    版式朴素一点，但内容不丢，用户可以拿着看，也可以重跑换更好的版式。
    """
    s = str(html or "")
    if not s:
        return s
    lt, gt = s.rfind("<"), s.rfind(">")
    if lt > gt:  # 末尾停在半个标签里
        s = s[:lt]
    opens = len(_SECTION_OPEN_RE.findall(s))
    closes = len(re.findall(r"</section\s*>", s, re.I))
    # 段落标签也要收口（截断常停在 <p> 里），先补 p 再补 section
    p_opens = len(re.findall(r"<p\b", s, re.I))
    p_closes = len(re.findall(r"</p\s*>", s, re.I))
    if p_opens > p_closes:
        s = s.rstrip() + ("</p>" * (p_opens - p_closes))
    if opens > closes:
        s = s.rstrip() + ("</section>" * (opens - closes))
    return s


def _colors(theme):
    c = (theme or {}).get("colors") or {}
    return {
        "text": c.get("text") or "#3f3f3f",
        "accent": c.get("accent") or c.get("primary") or "#c0392b",
        "bg": c.get("bg") or "#ffffff",
    }


def _plain_section(text, theme):
    col = _colors(theme)
    return (
        f'<section style="margin:0 0 16px;padding:0 4px;">'
        f'<p style="margin:0;font-size:15px;line-height:1.9;color:{col["text"]};'
        f'letter-spacing:0.4px;text-align:justify;">{_esc(text)}</p>'
        f"</section>"
    )


def _insert_before_signature(html, block):
    """插到最后一个「签名类」section 之前；找不到签名区就追加到末尾"""
    matches = list(_SECTION_OPEN_RE.finditer(html))
    if matches:
        last_start = matches[-1].start()
        tail = html[last_start:]
        head_text = plain_text(tail)[:120]
        if any(k in head_text for k in SIGNATURE_HINTS):
            return html[:last_start] + block + "\n" + html[last_start:]
    return html.rstrip() + "\n" + block


def _split_sentences(para):
    parts = re.split(r"(?<=[。！？!?])", str(para or ""))
    return [p.strip() for p in parts if p.strip()]


def missing_fragments(text, out_norm, min_cjk=8):
    """一段里「真正没进成品」的句子（部分改写时只补缺的那几句，避免整段重复）"""
    frags = []
    buf = ""
    for s in _split_sentences(text):
        if cjk_count(s) < min_cjk:
            # 太短的句子（"是的。"）单独判没意义，跟相邻句合并处理
            buf += s
            continue
        piece = buf + s
        buf = ""
        if _coverage(_norm(piece), out_norm) < 0.5:
            frags.append(piece)
    if buf and _coverage(_norm(buf), out_norm) < 0.5:
        # 结尾的短句单独判（顺序不能乱，别往前面已补的片段里塞）
        frags.append(buf)
    return frags


def backfill(article, html, theme, missing=None):
    """把缺失内容按原文顺序补回（朴素正文段，配色跟主题走）

    精度策略：先按句判断，只补真正缺失的句子；整段都缺 → 整段补。
    返回 (new_html, info)，info.texts 是实际补回的文本片段。

    ⚠️ 三条血泪教训（2026-11-28，06 数据信息图那篇）：
    ① 判"缺失"必须用**两级**口径（8字窗口 + 二元组），只按 8 字窗口会把
       "正文被做成图表柱状标签"误判成漏段 → 文末粘一份纯文本，读者眼里就是重复。
    ② 调用侧传进来的 missing 可能是**上一版 HTML** 的结果；这里必须按当前 html
       重新确认一次，不能照单全收。
    ③ 补完一段后要**重新算覆盖率**（out_norm 已更新），否则同一批文字会被补第二遍。
    """
    info = {"appended": 0, "texts": [], "mode": "sentence", "skipped_present": 0}
    if missing is None:
        missing = audit(article, html)["missing"]
    if not missing:
        return html, info
    out = html
    out_norm = _norm(out)
    out_grams = {out_norm[i:i + 2] for i in range(len(out_norm) - 1)} if out_norm else set()
    for item in missing:
        # ② 按当前 html 复核：这一段其实已经在了（可能被拆进图表/卡片）就别补
        pn = _norm(item.get("text") or "")
        if pn and _bigram_rate(pn, out_norm, out_grams) >= BIGRAM_PRESENT_RATIO:
            info["skipped_present"] += 1
            continue
        frags = missing_fragments(item["text"], out_norm)
        # 只补「有实义」的片段：实测出现过只回填一个 `”` 的荒唐情况
        # （整段其实已在，只是短句窗口没命中 → 尾巴上剩个引号被当成缺失内容）。
        frags = [f for f in frags if cjk_count(f) >= 4]
        if not frags:
            continue
        # ③ 补之前再确认一次这些片段真的不在（防止多段之间互相包含）
        frags = [f for f in frags if _bigram_rate(_norm(f), out_norm, out_grams) < 0.9]
        if not frags:
            info["skipped_present"] += 1
            continue
        block = _plain_section(" ".join(frags), theme)
        out = _insert_before_signature(out, block)
        out_norm = _norm(out)
        out_grams = {out_norm[i:i + 2] for i in range(len(out_norm) - 1)} if out_norm else set()
        info["appended"] += 1
        info["texts"].append(" ".join(frags))
    return out, info


def number_paragraphs(article, limit=9000):
    """给 prompt 的「§N 段落清单」（方案二：让模型有显式锚点）

    注意：只改送给模型的那份文本，不改用户/文章本身。
    """
    text = str(article or "")[:limit]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) <= 1:
        parts = [p.strip() for p in re.split(r"(?<=[。！？!?])", text) if p.strip()]
        lines = parts
    out = []
    for i, ln in enumerate(lines, 1):
        out.append(f"§{i} {ln}")
    return "\n".join(out), len(lines)


_MARK_LEAK_RE = re.compile(r"[§¶]\s*\d+\s*")


def strip_number_marks(html):
    """模型偶尔把 §N 抄进正文 → 剥掉（只剥「§数字」，正文里正常不会出现这个符号）"""
    return _MARK_LEAK_RE.sub("", str(html or ""))
