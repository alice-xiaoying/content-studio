# -*- coding: utf-8 -*-
"""只镜像 frontend/dist 到 sandbox / 便携包 / staging（源码只在开发树，包内没有 src）。"""
import os, shutil, hashlib

DEV = r'D:\content-studio'
V2 = r'D:\content-studio-v2'
TGTS = [
    os.path.join(V2, 'sandbox-fresh'),
    os.path.join(V2, 'output', 'ContentStudio-v2.1.1'),
    os.path.join(V2, 'staging'),
]


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


SRCD = os.path.join(DEV, 'frontend', 'dist')
new = {}
for root, _, fs in os.walk(SRCD):
    for f in fs:
        p = os.path.join(root, f)
        new[os.path.relpath(p, SRCD)] = md5(p)
print('dist files:', len(new))
for t in TGTS:
    T = os.path.join(t, 'frontend', 'dist')
    if not os.path.isdir(T):
        print('no dist:', T)
        continue
    copied = deleted = 0
    for rel, h in new.items():
        tp = os.path.join(T, rel)
        if os.path.exists(tp) and md5(tp) == h:
            continue
        os.makedirs(os.path.dirname(tp), exist_ok=True)
        shutil.copy2(os.path.join(SRCD, rel), tp)
        copied += 1
    for root, _, fs in os.walk(T):
        for f in fs:
            rel = os.path.relpath(os.path.join(root, f), T)
            if rel not in new:
                os.remove(os.path.join(root, f))
                deleted += 1
    print('dist %s -> copied %d, deleted %d' % (t, copied, deleted))
