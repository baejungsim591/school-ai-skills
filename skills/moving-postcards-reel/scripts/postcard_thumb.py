"""무빙 포스트카드 썸네일: 가로(1280x720) 2장 + 쇼츠 세로(1080x1920) 2장.
python postcard_thumb.py cfg.json  →  thumb_가로_A.jpg, thumb_가로_B.jpg, thumb_세로_A.jpg, thumb_세로_B.jpg
cfg의 "thumb": {"strips": [클립이름...], "hero": 클립이름}  (클립 이름은 cfg "clips" 것)
"""
import sys, importlib.util, os
import numpy as np, cv2

spec = importlib.util.spec_from_file_location("pc", os.path.join(os.path.dirname(os.path.abspath(__file__)), "postcard.py"))
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)  # cfg는 sys.argv[1]에서 읽힘
T = pc.CFG["thumb"]


def still(name):
    f, cx = pc.frame_at(name, 0.3, 0.5)
    return f, cx


def title_on(c, y, size, sub=True):
    W = c.shape[1]
    t = pc.CFG["title"]
    s = pc.fit_size(t, size, W - 60, 0.06)
    im = pc.text_img(t, s, pc.RED, int(s * 0.06))
    x = (W - im.shape[1]) // 2
    k = pc.text_img(pc.CFG.get("kicker", ""), max(22, s // 5))
    pc.paste(c, k, x + 4, y - k.shape[0] - 4)
    if pc.CFG.get("kicker_right"):
        kr = pc.text_img(pc.CFG["kicker_right"], max(22, s // 5))
        pc.paste(c, kr, x + im.shape[1] - kr.shape[1], y - kr.shape[0] - 4)
    pc.paste(c, im, x, y)
    if sub and pc.CFG.get("sub"):
        si = pc.text_img(pc.CFG["sub"], max(24, s // 4), (235, 235, 235), 4)
        pc.paste(c, si, (W - si.shape[1]) // 2, y + im.shape[0] + 10)


def strips(w, h, names, band):
    c = np.zeros((h, w, 3), np.uint8)
    n = len(names)
    sw = w // n
    y0 = (h - band) // 2
    for k, nm in enumerate(names):
        f, cx = still(nm)
        c[y0:y0 + band, k * sw + 3:(k + 1) * sw - 3] = pc.cover(f, sw - 6, band, cx)
    return c


def hero(w, h, name, band_frac):
    c = np.zeros((h, w, 3), np.uint8)
    f, cx = still(name)
    bh = int(h * band_frac)
    y0 = int(h * 0.42)
    c[y0:y0 + bh] = pc.cover(f, w, bh, cx)
    return c, y0


out = {}
# 세로 A: 띠 콜라주 위아래 + 가운데 검은 띠에 제목
c = strips(1080, 1920, T["strips"], 1920)
c[700:1180] = (c[700:1180] * 0.08).astype(np.uint8)
title_on(c, 860, 220)
out["thumb_세로_A.jpg"] = c
# 세로 B: 대표 장면 띠 + 위에 제목
c, y0 = hero(1080, 1920, T["hero"], 0.40)
title_on(c, y0 - 260, 220)
out["thumb_세로_B.jpg"] = c
# 가로 A: 띠 7개 + 가운데 검은 띠
c = strips(1280, 720, (T["strips"] * 2)[:7], 720)
c[250:470] = (c[250:470] * 0.08).astype(np.uint8)
title_on(c, 300, 150)
out["thumb_가로_A.jpg"] = c
# 가로 B: 왼쪽 대표 장면, 오른쪽 검정에 제목
c = np.zeros((720, 1280, 3), np.uint8)
f, cx = still(T["hero"])
c[:, :640] = pc.cover(f, 640, 720, cx)
r = np.zeros((720, 640, 3), np.uint8)
title_on(r, 300, 120)
c[:, 640:] = r
out["thumb_가로_B.jpg"] = c

for fn, img in out.items():
    if CFG_GRAIN := pc.CFG.get("grain", 6):
        g = np.random.default_rng(2).normal(0, CFG_GRAIN, img.shape[:2] + (1,)).astype(np.float32)
        img = np.clip(img.astype(np.float32) + g, 0, 255).astype(np.uint8)
    cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tofile(fn)
    print(fn)
