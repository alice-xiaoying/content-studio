# -*- coding: utf-8 -*-
"""知识类题材组（天文 / 数理 / 化学生物 / 科学仪器 / 工程 / 学术）。

为什么单开一个文件：生活类题材（果蔬/家居/服饰）画法天然偏"日常插画"，
而科学、数学类文章需要的是**蚀刻版画、技术制图、线框、极简符号**这条路子。
两组题材混在一张表里，风格轮换会把版画轮给苹果、把粉彩轮给原子轨道。

用法:
  python tools/illust_subjects_know.py --merge    # 合并进 _subjects.json（同名 cat 整组替换）
  python tools/illust_subjects_know.py --stats
"""
import argparse
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBJ = os.path.join(ROOT, "data", "illust", "_subjects.json")

# 科学类的色板一律冷、低饱和：靛蓝/石墨/青灰/米白，最多一点朱红当强调
COOL = ["ink blue, slate grey and ivory",
        "indigo, pale blue grey and bone white",
        "graphite, steel grey and warm cream"]

NEW_GROUPS = [
    {
        "cat": "天文",
        "palettes": COOL + ["dusty violet, charcoal and ivory"],
        "styles": ["etching", "diagram", "glyph", "wire", "etching"],
        "subjects": [
            ("ringed-planet", "planet with a thin tilted ring circling it", 3),
            ("crescent-moon", "crescent moon shape", 2),
            ("constellation", "a few small dots joined by thin straight lines", 3),
            ("comet", "comet with a small round head and one long tapered tail", 2),
            ("dish", "large parabolic radio telescope dish tilted upward on a yoke mount", 2),
            ("armillary", "armillary sphere of three intersecting metal rings on a stand", 2),
            ("eclipse", "small dark disc in front of a larger outlined disc", 2),
            ("galaxy", "spiral galaxy seen from above with two curved arms", 2),
            ("sun", "round sun disc with a ring of straight pointed rays", 2),
            ("observatory", "domed observatory with a narrow slit along the roof", 1),
            ("star-4pt", "four pointed star with long narrow points", 2),
            ("orbit-path", "small circle riding an elliptical path around a larger circle", 2),
            ("meteor", "three short streaks falling at an angle", 1),
            ("globe-grid", "sphere drawn with latitude and longitude lines", 2),
        ],
    },
    {
        "cat": "数理",
        "palettes": COOL,
        "styles": ["wire", "glyph", "etching", "schematic", "wire"],
        "subjects": [
            ("icosahedron", "regular icosahedron made of twenty triangles", 3),
            ("dodecahedron", "regular dodecahedron made of twelve pentagons", 2),
            ("octahedron", "regular octahedron of eight triangles", 2),
            ("tetrahedron", "regular tetrahedron of four triangles", 2),
            ("cube-frame", "wireframe cube with every edge drawn through", 2),
            ("torus", "smooth torus ring seen at a slight angle", 2),
            ("mobius", "moebius strip twisted once and joined into a loop", 2),
            ("trefoil", "trefoil knot drawn as one continuous closed curve", 2),
            ("hypercube", "wireframe hypercube of two nested cubes joined corner to corner", 2),
            ("solids-row", "three solids in a row: a cone, a sphere and a cylinder", 2),
            ("abacus", "abacus frame with vertical rods and rows of beads", 2),
            ("slide-rule", "slide rule with a sliding middle bar", 1),
            ("dividers", "pair of drawing dividers joined at the top hinge", 2),
            ("protractor", "semicircular protractor with plain radial graduation lines", 1),
            ("spiral-grid", "square spiral of straight lines turning inward", 1),
        ],
    },
    {
        "cat": "化学生物",
        "palettes": COOL + ["moss green, charcoal and bone white"],
        "styles": ["etching", "schematic", "line", "glyph", "etching"],
        "subjects": [
            ("flask", "conical erlenmeyer flask with a narrow neck", 2),
            ("round-flask", "round bottom flask with a long straight neck", 2),
            ("test-tube", "single test tube standing upright", 2),
            ("tube-rack", "wooden rack holding a row of test tubes", 1),
            ("beaker", "beaker with a small pouring lip", 2),
            ("burette", "long burette with a stopcock near the bottom", 1),
            ("cylinder", "tall graduated measuring cylinder", 1),
            ("petri", "shallow round petri dish with a lid slightly ajar", 1),
            ("molecule", "ball and stick model of a molecule with six atoms", 3),
            ("benzene", "hexagon ring of six atoms with alternating double bonds", 2),
            ("dna", "DNA double helix standing upright", 3),
            ("cell", "round cell with a nucleus and a few organelles", 2),
            ("neuron", "nerve cell with a round body and branching dendrites", 2),
            ("butterfly", "butterfly specimen with wings spread flat", 2),
            ("ammonite", "spiral ammonite fossil shell", 2),
            ("leaf-veins", "single leaf with a clear branching vein pattern", 2),
        ],
    },
    {
        "cat": "科学仪器",
        "palettes": COOL + ["brass, charcoal and cream"],
        "styles": ["etching", "schematic", "line", "wire", "etching"],
        "subjects": [
            ("microscope", "upright optical microscope with an eyepiece tube and a stage", 3),
            ("telescope", "long refracting telescope tube on a wooden tripod", 3),
            ("balance", "two pan beam balance with a central pillar", 2),
            ("magnet", "horseshoe magnet with two flat pole ends", 2),
            ("pendulum", "pendulum clock with a round dial and a swinging bob", 2),
            ("caliper", "vernier caliper with two jaws", 1),
            ("sextant", "sextant with an arc frame and a small telescope", 1),
            ("astrolabe", "astrolabe disc with an engraved rotating plate", 1),
            ("hourglass", "hourglass in a wooden frame with sand in the top bulb", 2),
            ("magnifier", "round magnifying glass with a short handle", 2),
            ("prism", "triangular glass prism with one beam entering and splitting", 2),
            ("barometer", "round aneroid barometer dial in a metal case", 1),
            ("thermometer", "glass thermometer with a bulb at the bottom", 1),
            ("gyroscope", "gyroscope of three nested rings around a spinning disc", 2),
        ],
    },
    {
        "cat": "工程",
        "palettes": COOL + ["rust red, graphite and cream"],
        "styles": ["schematic", "wire", "glyph", "line", "schematic"],
        "subjects": [
            ("pulley", "pulley block with a rope over the wheel", 2),
            ("crank", "crank shaft with a handle and a connecting rod", 1),
            ("cam", "cam disc with a follower arm resting on it", 1),
            ("bolt", "hex bolt with a matching nut", 2),
            ("spring", "coil spring standing on end", 2),
            ("pipe-elbow", "elbow pipe joint with two flanged ends", 2),
            ("valve", "pipe valve with a round hand wheel on top", 1),
            ("bearing", "ball bearing with a ring of balls between two races", 2),
            ("arch-bridge", "stone arch bridge with three arches", 2),
            ("truss", "triangular truss beam of straight members", 2),
            ("turbine", "turbine wheel with curved blades around a hub", 2),
            ("propeller", "three blade propeller on a short shaft", 2),
            ("circuit", "circuit board traces turning at right angles between round pads", 2),
            ("antenna", "lattice antenna tower with cross arms", 1),
        ],
    },
    {
        "cat": "学术",
        "palettes": ["sepia, charcoal and cream",
                     "ink black, warm cream and cinnabar red",
                     "dusty blue, parchment and slate grey"],
        "styles": ["woodcut", "etching", "line", "silhouette", "etching"],
        "subjects": [
            ("open-book", "open book with both pages curving up from the spine", 2),
            ("book-stack", "stack of three closed books with visible spines", 2),
            ("quill", "quill pen standing in a small ink pot", 2),
            ("scroll", "rolled parchment scroll with both ends curled", 2),
            ("wax-seal", "round wax seal with a pressed emblem", 2),
            ("globe", "desk globe on a tilted axis with a curved stand", 2),
            ("compass-rose", "eight pointed compass rose", 2),
            ("map", "folded map sheet with a crease grid", 1),
            ("candle", "candle with a flame and a drip down one side", 2),
            ("oil-lamp", "oil lamp with a glass chimney", 1),
            ("laurel", "laurel wreath of two curved branches", 2),
            ("bookshelf", "shelf of upright books with uneven heights", 1),
            ("inkstone", "flat ink stone with a grinding well", 1),
            ("seal-stamp", "square seal stamp with a carved base", 1),
            ("loupe", "jeweller loupe with a folded frame", 1),
        ],
    },
]


def load():
    return json.load(open(SUBJ, encoding="utf-8"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--merge", action="store_true")
    p.add_argument("--stats", action="store_true")
    a = p.parse_args()
    data = load()
    if a.stats or not a.merge:
        for g in data["groups"]:
            print(f"{g['cat']:<8} {len(g['subjects']):>3} 主体 "
                  f"{sum(s[2] for s in g['subjects']):>3} 张  风格={','.join(g.get('styles', [])) or '默认'}")
        print("合计", sum(len(g["subjects"]) for g in data["groups"]), "主体")
        return

    shutil.copy(SUBJ, SUBJ.replace(".json", ".bak.json"))
    have = {g["cat"]: i for i, g in enumerate(data["groups"])}
    for g in NEW_GROUPS:
        if g["cat"] in have:
            data["groups"][have[g["cat"]]] = g
        else:
            data["groups"].append(g)
    json.dump(data, open(SUBJ, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("merged ->", len(data["groups"]), "groups,",
          sum(len(g["subjects"]) for g in data["groups"]), "subjects")


if __name__ == "__main__":
    main()
