# -*- coding: utf-8 -*-
"""扫 manifest + _alpha，生成 data/illust/index.json — 排版产线按题材/画法取素材的唯一入口。

结构:
{
  "count": 953,
  "cats": {"果蔬": {"count": 90, "subjects": ["apple", "pear", ...],
                    "items": [{"id","base","file","alpha","style","tone"}]}},
  "by_tone": {"color": [...], "mono": [...]},
  "by_style": {"flat": [...], ...}
}

用法: python tools/illust_index.py [--csv data/illust/_index.csv]
"""
import argparse
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "illust")
ALPHA = os.path.join(SRC, "_alpha")


def build():
    man = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
    alpha_stems = {os.path.splitext(f)[0] for f in os.listdir(ALPHA)} if os.path.isdir(ALPHA) else set()
    out = {"count": 0, "cats": {}, "by_tone": {"color": [], "mono": []}, "by_style": {}}
    for it in man.get("items", []):
        stem = it["id"].replace("/", "__")
        # 白底原图已在 2026-12-01 清理（省 302MB），现在以抠图为准；
        # 需要原图时可从 _spec_*.json 的 seed 重出。
        if stem not in alpha_stems:
            continue
        cat, _, rest = it["id"].partition("/")
        base = re.sub(r"-[a-z]$", "", rest)
        rec = {
            "id": it["id"], "base": base, "cat": cat,
            "file": "data/illust/_alpha/" + stem + ".png",
            "alpha": "data/illust/_alpha/" + stem + ".png",
            "style": it.get("style", ""), "tone": it.get("tone", "") or "color",
            "w": it.get("w", 0), "h": it.get("h", 0),
        }
        c = out["cats"].setdefault(cat, {"count": 0, "subjects": [], "items": []})
        c["count"] += 1
        c["items"].append(rec)
        if base not in c["subjects"]:
            c["subjects"].append(base)
        out["by_tone"].setdefault(rec["tone"], []).append(it["id"])
        out["by_style"].setdefault(rec["style"], []).append(it["id"])
        out["count"] += 1
    for c in out["cats"].values():
        c["subjects"].sort()
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--csv", default="")
    a = p.parse_args()
    idx = build()
    json.dump(idx, open(os.path.join(SRC, "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"{idx['count']} items / {len(idx['cats'])} cats")
    for cat, c in sorted(idx["cats"].items(), key=lambda kv: -kv[1]["count"]):
        print(f"  {cat:6s} {c['count']:4d}  items  {len(c['subjects']):3d} subjects")
    print("tone:", {k: len(v) for k, v in idx["by_tone"].items()})
    print("style:", {k: len(v) for k, v in sorted(idx["by_style"].items())})
    if a.csv:
        path = a.csv if os.path.isabs(a.csv) else os.path.join(ROOT, a.csv)
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write("cat,base,style,tone,file\n")
            for cat, c in idx["cats"].items():
                for it in c["items"]:
                    f.write(f"{cat},{it['base']},{it['style']},{it['tone']},{it['file']}\n")
        print("csv ->", path)


if __name__ == "__main__":
    main()
