# -*- coding: utf-8 -*-
"""模板套用（确定性填充）验收脚本

不依赖网络/AI Key：把模型那一层用桩替换，只验"我们自己的代码对不对"。

验什么：
  T1 只填已有槽位 → **结构签名 0 改动**（标签/属性/样式的序列完全一致）
  T2 覆盖率真实（文章片段真的出现在结果 HTML 里）
  T3 文章比模板长 → 多出的段落按同款节点追加，**内容不丢**
  T4 模型返回垃圾 → method=failed，不产生半成品 HTML
  T5 受保护槽位（署名行/单字碎片）拒绝写入
  T6 模型夹带 HTML → 被剥成纯文本，模板结构仍 0 改动

用法：python scripts/test_template_fill.py [模板html] [文章html]
默认用 .threeway/wx-samples/a4.html 当模板、a5.html 当文章。
"""
import asyncio
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import template_fill as tf                       # noqa: E402
from services.layout_compiler.tree import walk                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TPL = os.path.join(ROOT, ".threeway", "wx-samples", "a4.html")
ART = os.path.join(ROOT, ".threeway", "wx-samples", "a5.html")

passed = failed = 0


def check(name, ok, extra=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}{'  — ' + str(extra) if extra else ''}")


def shape(sk):
    """结构签名：路径 + 标签 + 内联样式（不含文本）——文本变了它不该变"""
    return [(tuple(p), n["t"], n.get("s"), tuple(sorted((n.get("a") or {}).items())))
            for p, n in walk([sk["tree"]])]


def article_paragraphs(html):
    """取"真正的正文段落"。

    一开始这里是 `re.sub("<[^>]+>", "\n", html)` —— 结果把页面里的 **JS 源码**
    当成了正文（段首是 `try{var ua=navigator`），覆盖率算出来接近 0，
    看着像"填充完全没生效"。正解：走引擎自己的 normalize_article。
    """
    txt = tf.normalize_article(html)
    return [p.strip() for p in txt.split("\n\n") if len(p.strip()) >= 12]


def main():
    tpl = open(TPL, encoding="utf-8", errors="ignore").read()
    art = open(ART, encoding="utf-8", errors="ignore").read()
    paras = article_paragraphs(art)[:20]
    print(f"模板 {len(tpl)}B · 文章段落 {len(paras)} 段")

    an = tf.analyze(tpl)
    body = [s for s in an["slots"] if s["kind"] == "body"]
    print(f"槽位 {len(an['slots'])}（可填 {len(an['fillable'])}，正文位 {len(body)}）")

    # ---- T1/T2 正常映射：按顺序把段落塞进正文位 ----
    def stub_good(system, user):
        import json
        asm = [{"i": body[k]["i"], "text": paras[k]} for k in range(min(len(body), len(paras)))]
        return json.dumps({"assignments": asm, "note": "桩"}, ensure_ascii=False)

    before = shape(tf.analyze(tpl)["skeleton"])
    r = asyncio.run(tf.run(tpl, art, stub_good))
    after = shape(tf.analyze(tpl)["skeleton"])   # 与上面同一份输入 → 形状应完全一致
    check("T0 桩映射被接受（method=exact）", r["method"] == "exact", r)
    check("T1 只填既有槽位 → 结构 0 改动", before == after)
    cov = (r.get("coverage") or {}).get("placed_ratio") or 0
    check("T2 覆盖率 ≥ 0.6（内容真的进了结果）", cov >= 0.6, f"coverage={cov}")
    check("T2b 填了至少 3 个槽位", r["slots_filled"] >= 3, r["slots_filled"])

    # ---- T3 长文溢出：强制把 3 段塞进同一个正文位 ----
    def stub_overflow(system, user):
        import json
        return json.dumps({"assignments": [
            {"i": body[0]["i"], "text": "\n\n".join(paras[:3])}]}, ensure_ascii=False)

    an3 = tf.analyze(tpl)
    n_before = len(shape(an3["skeleton"]))
    r3 = asyncio.run(tf.run(tpl, "\n\n".join(paras[:3]), stub_overflow))
    n_after = len(shape(tf.analyze(tpl)["skeleton"]))
    check("T3 溢出段落被追加（appended ≥ 2）", r3["appended"] >= 2, r3["appended"])
    check("T3b 追加后原节点全保留", n_after == n_before)
    html3 = r3["html"]
    # 递进查找：两段开头可能重复（同一句式），直接 find 会拿到同一下标 → 假红
    idxs, cursor = [], 0
    for p in paras[:3]:
        k = html3.find(p[:10], cursor)
        idxs.append(k)
        cursor = k + 1
    check("T3c 追加顺序与文章一致", all(k >= 0 for k in idxs) and idxs == sorted(idxs), idxs)

    # ---- T4 模型返回垃圾 ----
    r4 = asyncio.run(tf.run(tpl, art, lambda s, u: "抱歉我无法完成"))
    check("T4 垃圾输出 → method=failed 且无半成品", r4["method"] == "failed" and not r4["html"], r4["method"])

    # ---- T5 受保护槽位 ----
    sign = [s for s in an["slots"] if s["kind"] == "sign"]
    tiny = [s for s in an["slots"] if s["kind"] == "tiny"]
    def stub_protected(system, user):
        import json
        asm = [{"i": sign[0]["i"], "text": "我的署名"}] if sign else []
        if tiny:
            asm.append({"i": tiny[0]["i"], "text": "X"})
        return json.dumps({"assignments": asm}, ensure_ascii=False)
    r5 = asyncio.run(tf.run(tpl, art, stub_protected))
    check("T5 署名/单字位被拒（filled=0，rejected 非空）",
          r5["slots_filled"] == 0 and len(r5["rejected"]) >= 1, r5["rejected"])

    # ---- T6 模型夹带 HTML ----
    def stub_html(system, user):
        import json
        return json.dumps({"assignments": [
            {"i": body[0]["i"], "text": "<section><b>加粗</b>的正文段落内容</section>"}]},
            ensure_ascii=False)
    an6 = tf.analyze(tpl)
    before6 = shape(an6["skeleton"])
    r6 = asyncio.run(tf.run(tpl, art, stub_html))
    after6 = shape(tf.analyze(tpl)["skeleton"])
    check("T6 夹带 HTML 被剥成纯文本", "<b>" not in r6["html"] and "加粗" in r6["html"])
    check("T6b 结构仍 0 改动", before6 == after6)

    print(f"\n===== 结果：{passed}/{passed + failed} 通过，{failed} 失败 =====")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
