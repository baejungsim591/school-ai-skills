"""레이스 중계 스타일 유튜브 썸네일 — 1280x720(가로)·1080x1920(--shorts), 형광 연두·LIVE 배지·체크무늬.
python race_thumb.py [--cfg race_thumb.json] [--shorts]  →  썸네일_1~3.jpg / 쇼츠썸네일_1~3.jpg
race_thumb.json 예:
{"photos": {"run": "달려오는_장면.jpg", "group": "단체사진.jpg", "bg": "배경.jpg", "hero": "주인공_사진.jpg"},
 "run": ["끝까지", "달린다!"], "place": "○○ 자전거길", "group": ["전원 완주!"], "finish": "FINISH 11:30",
 "hero": ["최연소 선수", "출전!"], "hero_label": "1학년 선수"}
학생 실명은 hero_label에 넣지 않는다(학년·역할만).
사람은 rembg로 오려 흰 테두리를 두르고 배경보다 앞에 세운다.
"""
import os, sys
import numpy as np, cv2
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pro_edit

TW, TH = 1280, 720
FONT = os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts/BMDOHYEON_ttf.ttf")
LIME, INK, RED, WHITE = (198, 255, 0), (14, 16, 20), (255, 48, 64), (255, 255, 255)
F = lambda s: ImageFont.truetype(FONT, s)
_cp = sys.argv[sys.argv.index("--cfg") + 1] if "--cfg" in sys.argv else "race_thumb.json"
import json
C = json.load(open(_cp, encoding="utf-8")) if os.path.exists(_cp) else {}
P = C.get("photos", {})
RUN = C.get("run", ["끝까지", "달린다!"]); PLACE = C.get("place", "")
GROUP = C.get("group", ["전원 완주!"]); FINISH = C.get("finish", "FINISH")
HERO = C.get("hero", ["최연소 선수", "출전!"]); HERO_LABEL = C.get("hero_label", "")


def load(p):
    return ImageOps.exif_transpose(Image.open(p)).convert("RGB")


def cover(im, w, h, fx=0.5, fy=0.5):
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l = int(min(max(fx * im.width - w / 2, 0), im.width - w)); t = int(min(max(fy * im.height - h / 2, 0), im.height - h))
    return im.crop((l, t, l + w, t + h))


def cutout(im, outline=10, keep=None):
    """사람 오려내기 → 흰 테두리 RGBA. keep=(x0,y0,x1,y1) 비율이면 그 영역의 사람만"""
    rgb = np.asarray(im)
    m = pro_edit.person_mask(rgb)
    if keep:
        k = np.zeros_like(m); h, w = m.shape
        k[int(keep[1] * h):int(keep[3] * h), int(keep[0] * w):int(keep[2] * w)] = 1
        m = m * k
    a = (m * 255).astype(np.uint8)
    ring = cv2.dilate((a > 100).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (outline * 2 + 1,) * 2))
    ring = cv2.GaussianBlur(ring, (3, 3), 0)
    out = np.zeros((*a.shape, 4), np.uint8)
    out[..., :3] = 255; out[..., 3] = ring
    person = np.dstack([rgb, a])
    o = Image.fromarray(out); o.alpha_composite(Image.fromarray(person))
    return o


def shadow_text(base, xy, lines, size, colors, anchor="la", stroke=12, gap=1.08):
    """여러 줄 굵은 글씨(검은 테두리 + 그림자). colors: 줄마다 색"""
    d = ImageDraw.Draw(base)
    f = F(size)
    x, y = xy
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
    for i, ln in enumerate(lines):
        ds.text((x + 8, y + 10 + i * size * gap), ln, font=f, fill=(0, 0, 0, 170), anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    for i, ln in enumerate(lines):
        d.text((x, y + i * size * gap), ln, font=f, fill=colors[i % len(colors)], anchor=anchor, stroke_width=stroke, stroke_fill=INK)


def live_badge(base, x=34, y=30, title="TOUR DE ASAN 2026"):
    d = ImageDraw.Draw(base)
    f = F(40); lw = int(f.getlength("LIVE")) + 84
    d.rounded_rectangle((x, y, x + lw, y + 66), 33, fill=RED)
    d.ellipse((x + 22, y + 24, x + 40, y + 42), fill=WHITE)
    d.text((x + 52, y + 33), "LIVE", font=f, fill=WHITE, anchor="lm")
    tf = F(36); tw = int(tf.getlength(title)) + 56; x0 = x + lw + 12
    d.polygon([(x0, y), (x0 + tw + 26, y), (x0 + tw, y + 66), (x0, y + 66)], fill=INK + (235,))
    d.rectangle((x0, y + 60, x0 + tw, y + 66), fill=LIME)
    d.text((x0 + 26, y + 31), title, font=tf, fill=WHITE, anchor="lm")


def checker(base, y, h=44, sq=22):
    d = ImageDraw.Draw(base)
    for i in range(0, TW // sq + 1):
        for j in range(h // sq):
            if (i + j) % 2 == 0:
                d.rectangle((i * sq, y + j * sq, i * sq + sq - 1, y + j * sq + sq - 1), fill=WHITE)
            else:
                d.rectangle((i * sq, y + j * sq, i * sq + sq - 1, y + j * sq + sq - 1), fill=INK)


def grade(im, dark=0.0, sat=1.15):
    a = np.asarray(im).astype(np.float32)
    g = a.mean(2, keepdims=True); a = g + (a - g) * sat
    a = a * (1 - dark)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def speed_lines(base, cx, cy, n=40, seed=3):
    rng = np.random.default_rng(seed)
    ov = Image.new("RGBA", base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for _ in range(n):
        a = rng.uniform(0, 2 * np.pi); r0 = rng.uniform(420, 600); r1 = r0 + rng.uniform(200, 500)
        d.line((cx + np.cos(a) * r0, cy + np.sin(a) * r0, cx + np.cos(a) * r1, cy + np.sin(a) * r1), fill=(255, 255, 255, 150), width=int(rng.uniform(3, 8)))
    base.alpha_composite(ov)


def thumb1(src):
    """달려오는 선수들(왼쪽) + '끝까지 달린다!'(오른쪽)"""
    im = load(src)
    w, h = im.size
    im = im.crop((int(w * 0.22), int(h * 0.12), int(w * 0.97), int(h * 0.12) + int(w * 0.75 * 9 / 16)))
    bg = grade(cover(im, TW, TH), 0.15).convert("RGBA")
    speed_lines(bg, TW * 0.36, TH * 0.45)
    ov = Image.new("RGBA", (TW, TH), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.polygon([(TW * 0.62, 0), (TW, 0), (TW, TH), (TW * 0.55, TH)], fill=INK + (175,))
    bg.alpha_composite(ov)
    shadow_text(bg, (TW * 0.635, 150), RUN, 138, [WHITE, LIME], stroke=12)
    d = ImageDraw.Draw(bg)
    lab = PLACE; lw = int(F(38).getlength(lab)) + 40
    if lab: d.rectangle((TW * 0.635, 480, TW * 0.635 + lw, 548), fill=LIME)
    if lab: d.text((TW * 0.635 + 20, 514), lab, font=F(38), fill=INK, anchor="lm")
    live_badge(bg)
    checker(bg, TH - 44)
    return bg


def thumb2(src):
    """단체사진 + 체크무늬 깃발 + '전원 완주!'"""
    im = load(src)
    bg = grade(cover(im, TW, TH, 0.5, 0.5), 0.05).convert("RGBA")
    ov = Image.new("RGBA", (TW, TH), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for y in range(0, 300):
        d.line((0, y, TW, y), fill=(0, 0, 0, int(170 * (1 - y / 300))))
    bg.alpha_composite(ov)
    checker(bg, 110, 44, 22)
    shadow_text(bg, (TW / 2, 150), GROUP, 150, [LIME], anchor="mt", stroke=14)
    checker(bg, 320, 44, 22)
    live_badge(bg)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((TW - 330, 30, TW - 34, 96), 12, fill=INK + (235,))
    d.text((TW - 182, 63), FINISH, font=F(40), fill=LIME, anchor="mm")
    return bg


def thumb3(bg_src, kid_src):
    """흐린 배경 + 오려낸 최연소 선수 + '최연소 선수 출전!'"""
    bgim = load(bg_src)
    bg = grade(cover(bgim, TW, TH, 0.5, 0.5), 0.30, 1.25).filter(ImageFilter.GaussianBlur(2)).convert("RGBA")
    kid = load(kid_src)
    k = cutout(kid, 12)
    bb = k.getbbox(); k = k.crop(bb)
    s = TH * 1.02 / k.height
    k = k.resize((int(k.width * s), int(k.height * s)), Image.LANCZOS)
    bg.alpha_composite(k, (TW - k.width + 30, TH - k.height + 40))
    shadow_text(bg, (52, 190), HERO, 132, [WHITE, LIME], stroke=12)
    d = ImageDraw.Draw(bg)
    if HERO_LABEL:
        d.rectangle((52, 500, 52 + int(F(40).getlength(HERO_LABEL)) + 40, 568), fill=LIME)
        d.text((72, 534), HERO_LABEL, font=F(40), fill=INK, anchor="lm")
    live_badge(bg)
    checker(bg, TH - 44)
    return bg


if __name__ == "__main__" and "--shorts" not in sys.argv:
    outs = [thumb1(P["run"]), thumb2(P["group"]), thumb3(P["bg"], P["hero"])]
    for i, t in enumerate(outs, 1):
        t.convert("RGB").save(f"썸네일_{i}.jpg", quality=92)
        print(f"썸네일_{i}.jpg", os.path.getsize(f"썸네일_{i}.jpg") // 1024, "KB")


# ---------------- 쇼츠용 세로 썸네일 1080x1920 ----------------
# 쇼츠 화면은 아래 약 20%(제목·채널명)와 오른쪽 아래(버튼)를 가리므로 큰 글씨는 위쪽 15~55%에 둔다.
VW, VH = 1080, 1920


def vbadge(base):
    live_badge(base, 40, 70)


def vchecker(base, y, h=48, sq=24):
    d = ImageDraw.Draw(base)
    for i in range(0, VW // sq + 1):
        for j in range(h // sq):
            d.rectangle((i * sq, y + j * sq, i * sq + sq - 1, y + j * sq + sq - 1), fill=WHITE if (i + j) % 2 == 0 else INK)


def vtext(base, y, lines, size, colors):
    shadow_text(base, (VW / 2, y), lines, size, colors, anchor="mt", stroke=14, gap=1.1)


def short1(src):
    """달려오는 선수들(얼굴은 위쪽) + '끝까지 달린다!'(가운데 아래, 쇼츠 UI 위)"""
    im = load(src)
    w, h = im.size
    cw = int(h * VW / VH)                                      # 세로 창 너비
    x0 = int(min(max(0.53 * w - cw * 0.55, 0), w - cw))
    bg = grade(cover(im.crop((x0, 0, x0 + cw, h)), VW, VH), 0.05).convert("RGBA")
    speed_lines(bg, VW * 0.5, VH * 0.35, 50)
    ov = Image.new("RGBA", (VW, VH), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for y in range(820, VH):
        d.line((0, y, VW, y), fill=(0, 0, 0, int(210 * min(1, (y - 820) / 260))))
    bg.alpha_composite(ov)
    vbadge(bg)
    vtext(bg, 960, RUN, 185, [WHITE, LIME])
    d = ImageDraw.Draw(bg)
    lab = PLACE; lw = int(F(48).getlength(lab)) + 50
    if lab: d.rectangle((VW / 2 - lw / 2, 1405, VW / 2 + lw / 2, 1491), fill=LIME)
    if lab: d.text((VW / 2, 1448), lab, font=F(48), fill=INK, anchor="mm")
    vchecker(bg, VH - 48)
    return bg


def short2(src):
    """단체사진(가로 전체가 보이게) + '전원 완주!'"""
    im = load(src)
    bg = grade(cover(im, VW, VH), 0.55).filter(ImageFilter.GaussianBlur(18)).convert("RGBA")
    ph = cover(im, VW, int(VW * 0.85), 0.5, 0.55)
    bg.alpha_composite(Image.new("RGBA", (VW, ph.height + 24), WHITE), (0, 880 - 12))
    bg.paste(ph, (0, 880))
    vbadge(bg)
    vchecker(bg, 230)
    vtext(bg, 300, C.get("group_v", GROUP), 200, [WHITE, LIME])
    vchecker(bg, 790)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((VW / 2 - 230, 880 + ph.height + 30, VW / 2 + 230, 880 + ph.height + 110), 14, fill=INK + (235,))
    d.text((VW / 2, 880 + ph.height + 70), FINISH, font=F(52), fill=LIME, anchor="mm")
    return bg


def short3(bg_src, kid_src):
    """흐린 배경 + 오려낸 최연소 선수 + '최연소 선수 출전!'"""
    bg = grade(cover(load(bg_src), VW, VH, 0.55, 0.5), 0.30, 1.25).filter(ImageFilter.GaussianBlur(3)).convert("RGBA")
    k = cutout(load(kid_src), 14); k = k.crop(k.getbbox())
    s = VH * 0.62 / k.height
    k = k.resize((int(k.width * s), int(k.height * s)), Image.LANCZOS)
    bg.alpha_composite(k, (VW // 2 - k.width // 2 + 40, VH - k.height - 120))
    vbadge(bg)
    vtext(bg, 230, HERO, 170, [WHITE, LIME])
    d = ImageDraw.Draw(bg)
    lab = HERO_LABEL; lw = int(F(56).getlength(lab)) + 60
    if lab: d.rectangle((VW / 2 - lw / 2, 640, VW / 2 + lw / 2, 734), fill=LIME)
    if lab: d.text((VW / 2, 687), lab, font=F(56), fill=INK, anchor="mm")
    vchecker(bg, VH - 48)
    return bg


if "--shorts" in sys.argv:
    outs = [short1(P["run"]), short2(P["group"]), short3(P["bg"], P["hero"])]
    for i, t in enumerate(outs, 1):
        t.convert("RGB").save(f"쇼츠썸네일_{i}.jpg", quality=92)
        print(f"쇼츠썸네일_{i}.jpg", os.path.getsize(f"쇼츠썸네일_{i}.jpg") // 1024, "KB")
