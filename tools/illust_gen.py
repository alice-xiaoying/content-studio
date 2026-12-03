# -*- coding: utf-8 -*-
"""插画素材批量生成器（走本机 ComfyUI / Z-Image-Turbo）。

用法:
    python tools/illust_gen.py spec.json [--only id1,id2] [--dry]

spec.json 形如:
[
  {"id":"autumn/maple-a","kind":"element","prompt":"...","w":768,"h":768,"seed":11},
  ...
]
产物: data/illust/<id>.png  +  data/illust/manifest.json
"""
import json, os, sys, time, hashlib, shutil, urllib.parse

import requests

HOST = os.environ.get("COMFY_HOST", "http://127.0.0.1:8188")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "illust")
COMFY_OUT = r"E:\ComfyUI-aki\ComfyUI-aki-v3.2\ComfyUI\output"

UNET = "z_image_turbo_nvfp4.safetensors"
CLIP = "qwen_3_4b_fp8_mixed.safetensors"
VAE = "ae.safetensors"


def graph(prompt, w, h, seed, prefix, steps=8, shift=3.0):
    return {
        "1": {"class_type": "UNETLoader",
              "inputs": {"unet_name": UNET, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": CLIP, "type": "lumina2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptySD3LatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "7": {"class_type": "ModelSamplingAuraFlow",
              "inputs": {"model": ["1", 0], "shift": shift}},
        "8": {"class_type": "KSampler",
              "inputs": {"model": ["7", 0], "positive": ["4", 0], "negative": ["5", 0],
                         "latent_image": ["6", 0], "seed": seed, "steps": steps,
                         "cfg": 1.0, "sampler_name": "res_multistep",
                         "scheduler": "simple", "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage",
               "inputs": {"images": ["9", 0], "filename_prefix": prefix}},
    }


def wait(pid, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = requests.get(f"{HOST}/history/{pid}", timeout=10).json()
        if pid in r:
            h = r[pid]
            st = h.get("status", {})
            if st.get("completed") or st.get("status_str") == "success":
                return h
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st, ensure_ascii=False)[:500])
        time.sleep(1.0)
    raise TimeoutError(pid)


def run_one(item):
    iid = item["id"].replace("/", "__")
    seed = item.get("seed") or int(hashlib.md5(item["id"].encode()).hexdigest()[:8], 16) % 10 ** 9
    g = graph(item["prompt"], item.get("w", 768), item.get("h", 768), seed, f"illust_lib/{iid}")
    r = requests.post(f"{HOST}/prompt", json={"prompt": g, "client_id": "illust_gen"}, timeout=30)
    r.raise_for_status()
    pid = r.json()["prompt_id"]
    h = wait(pid)
    imgs = []
    for node in h.get("outputs", {}).values():
        imgs += node.get("images", [])
    if not imgs:
        raise RuntimeError("no image in outputs")
    im = imgs[0]
    src = os.path.join(COMFY_OUT, im.get("subfolder", ""), im["filename"])
    dst = os.path.join(OUT, iid + ".png")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    return {"id": item["id"], "file": os.path.relpath(dst, ROOT).replace("\\", "/"),
            "prompt": item["prompt"], "seed": seed, "w": item.get("w", 768),
            "h": item.get("h", 768), "kind": item.get("kind", "element"),
            "cat": item.get("cat", ""), "style": item.get("style", ""),
            "tone": item.get("tone", ""), "palette": item.get("palette", ""),
            "model": "z_image_turbo_nvfp4", "ts": int(time.time())}


def main():
    spec_path = sys.argv[1]
    spec = json.load(open(spec_path, encoding="utf-8"))
    only = None
    for a in sys.argv[2:]:
        if a.startswith("--only="):
            only = set(a.split("=", 1)[1].split(","))
    if only:
        spec = [s for s in spec if s["id"] in only]

    os.makedirs(OUT, exist_ok=True)
    mpath = os.path.join(OUT, "manifest.json")
    man = {"items": []}
    if os.path.exists(mpath):
        try:
            man = json.load(open(mpath, encoding="utf-8"))
        except Exception:
            pass
    by_id = {i["id"]: n for n, i in enumerate(man["items"])}

    for n, item in enumerate(spec, 1):
        t0 = time.time()
        try:
            rec = run_one(item)
        except Exception as e:
            print(f"[{n}/{len(spec)}] FAIL {item['id']}: {e}", flush=True)
            continue
        if item["id"] in by_id:
            man["items"][by_id[item["id"]]] = rec
        else:
            man["items"].append(rec)
            by_id[item["id"]] = len(man["items"]) - 1
        json.dump(man, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"[{n}/{len(spec)}] ok {item['id']:28s} {time.time()-t0:5.1f}s -> {rec['file']}", flush=True)

    print(f"total {len(man['items'])} items in manifest")


if __name__ == "__main__":
    main()
